"""Chat: conversas e mensagens com a resposta em streaming (Server-Sent Events)."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agents.montagem import Agente
from app.api.deps import Sessoes, Usuario, get_agente, get_ip, get_limites
from app.repositories.contas import RepositorioConversas
from app.services.chat import conversar, transcricao
from app.services.limites import Limites

router = APIRouter(prefix="/api/conversas", tags=["chat"])

CONVERSA_NAO_ENCONTRADA = "Conversa não encontrada."
CONVERSA_OCUPADA = "Ainda estou respondendo a mensagem anterior. Espera um pouquinho."
MAX_MENSAGEM = 1000


class ConversaCriada(BaseModel):
    id: uuid.UUID


class ResumoConversa(BaseModel):
    id: uuid.UUID
    titulo: str | None
    criada_em: datetime
    atualizada_em: datetime


class NovaMensagem(BaseModel):
    texto: str = Field(min_length=1, max_length=MAX_MENSAGEM)


async def _conversa_do_usuario(sessoes: Sessoes, usuario: uuid.UUID, conversa: uuid.UUID) -> None:
    async with sessoes() as sessao:
        if not await RepositorioConversas(sessao).e_do_usuario(usuario, conversa):
            raise HTTPException(status.HTTP_404_NOT_FOUND, CONVERSA_NAO_ENCONTRADA)


@router.post("", status_code=status.HTTP_201_CREATED)
async def criar_conversa(usuario: Usuario, sessoes: Sessoes) -> ConversaCriada:
    async with sessoes.begin() as sessao:
        return ConversaCriada(id=await RepositorioConversas(sessao).criar(usuario))


@router.get("")
async def listar_conversas(usuario: Usuario, sessoes: Sessoes) -> list[ResumoConversa]:
    async with sessoes() as sessao:
        conversas = await RepositorioConversas(sessao).listar(usuario)
    return [
        ResumoConversa(
            id=c.id, titulo=c.titulo, criada_em=c.criada_em, atualizada_em=c.atualizada_em
        )
        for c in conversas
    ]


@router.get("/{conversa_id}")
async def ver_conversa(
    conversa_id: uuid.UUID,
    usuario: Usuario,
    sessoes: Sessoes,
    agente: Annotated[Agente, Depends(get_agente)],
) -> dict[str, Any]:
    await _conversa_do_usuario(sessoes, usuario, conversa_id)
    return await transcricao(agente, usuario, conversa_id)


@router.post(
    "/{conversa_id}/mensagens",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def mandar_mensagem(  # noqa: PLR0913, PLR0917 (dependências do FastAPI)
    conversa_id: uuid.UUID,
    mensagem: NovaMensagem,
    request: Request,
    usuario: Usuario,
    sessoes: Sessoes,
    agente: Annotated[Agente, Depends(get_agente)],
    limites: Annotated[Limites, Depends(get_limites)],
    ip: Annotated[str, Depends(get_ip)],
) -> StreamingResponse:
    """Manda a mensagem e devolve os eventos do agente conforme acontecem.

    Se o agente estava esperando a resposta de uma pergunta, o texto é a resposta.
    """
    await _conversa_do_usuario(sessoes, usuario, conversa_id)
    travas: dict[uuid.UUID, asyncio.Lock] = request.app.state.travas
    trava = travas.setdefault(conversa_id, asyncio.Lock())
    if trava.locked():
        raise HTTPException(status.HTTP_409_CONFLICT, CONVERSA_OCUPADA)
    # Pega a trava já, sem esperar nada no meio: duas mensagens juntas não passam
    await trava.acquire()
    try:
        aviso = await limites.mensagem(usuario, ip)
        if aviso is not None:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, aviso)
        async with sessoes.begin() as sessao:
            await RepositorioConversas(sessao).registrar_mensagem(conversa_id, mensagem.texto)
    except BaseException:
        trava.release()
        travas.pop(conversa_id, None)
        raise
    callback = request.app.state.callback_langfuse

    async def eventos() -> AsyncIterator[str]:
        try:
            async for evento in conversar(
                agente,
                mensagem.texto,
                usuario,
                conversa_id,
                [callback] if callback is not None else [],
            ):
                yield evento.sse()
        finally:
            trava.release()
            travas.pop(conversa_id, None)

    return StreamingResponse(
        eventos(),
        media_type="text/event-stream",
        # Sem cache e sem buffer no proxy: cada evento chega na hora
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
