"""Conta anônima por aparelho: criar, conferir e apagar tudo ("começar do zero")."""

import logging
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel

from app.api.deps import Sessoes, Usuario, get_ip, get_limites
from app.repositories.contas import RepositorioContas, RepositorioConversas
from app.services.limites import Limites

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/sessao", tags=["sessão"])


class SessaoCriada(BaseModel):
    token: str
    usuario_id: uuid.UUID


class SessaoAtual(BaseModel):
    usuario_id: uuid.UUID


@router.post("", status_code=status.HTTP_201_CREATED)
async def criar_sessao(
    sessoes: Sessoes,
    limites: Annotated[Limites, Depends(get_limites)],
    ip: Annotated[str, Depends(get_ip)],
) -> SessaoCriada:
    """Cria uma conta anônima. O navegador guarda o token e manda em cada chamada."""
    aviso = await limites.nova_conta(ip)
    if aviso is not None:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, aviso)
    await limites.limpar_antigos()
    async with sessoes.begin() as sessao:
        usuario_id, token = await RepositorioContas(sessao).criar()
    return SessaoCriada(token=token, usuario_id=usuario_id)


@router.get("")
async def sessao_atual(usuario: Usuario) -> SessaoAtual:
    """Confere se o token guardado ainda vale."""
    return SessaoAtual(usuario_id=usuario)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def apagar_tudo(request: Request, usuario: Usuario, sessoes: Sessoes) -> Response:
    """Começar do zero (LGPD): apaga as conversas, os carros, o histórico e a conta."""
    async with sessoes() as sessao:
        conversas = await RepositorioConversas(sessao).ids(usuario)
    checkpointer: Any = request.app.state.checkpointer
    if checkpointer is not None:
        for conversa in conversas:
            await checkpointer.adelete_thread(str(conversa))
    async with sessoes.begin() as sessao:
        await RepositorioContas(sessao).apagar(usuario)
    logger.info("Conta apagada a pedido", extra={"conversas": len(conversas)})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
