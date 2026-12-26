"""Dependências das rotas: banco, conta logada, IP e o agente."""

import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.montagem import Agente
from app.core.config import Settings
from app.repositories.contas import RepositorioContas
from app.services.limites import Limites

AGENTE_INDISPONIVEL = "O mecânico de bolso está fora do ar agora. Tente de novo mais tarde."
SEM_LOGIN = "Sessão inválida ou expirada. Abra o app de novo para criar outra."

_bearer = HTTPBearer(auto_error=False)


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_sessoes(request: Request) -> async_sessionmaker[AsyncSession]:
    sessoes: async_sessionmaker[AsyncSession] = request.app.state.sessoes
    return sessoes


def get_limites(request: Request) -> Limites:
    limites: Limites = request.app.state.limites
    return limites


def get_agente(request: Request) -> Agente:
    agente: Agente | None = request.app.state.agente
    if agente is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, AGENTE_INDISPONIVEL)
    return agente


def get_ip(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> str:
    """IP de quem chama. Atrás do proxy do Render, vem no X-Forwarded-For.

    Vale o último IP da lista, o que o proxy acrescentou: os primeiros quem chama
    pode inventar para fugir do limite.
    """
    if settings.confiar_no_proxy:
        encaminhado = request.headers.get("x-forwarded-for", "")
        ips = [ip.strip() for ip in encaminhado.split(",") if ip.strip()]
        if ips:
            return ips[-1]
    return request.client.host if request.client else "desconhecido"


async def get_usuario(
    credenciais: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    sessoes: Annotated[async_sessionmaker[AsyncSession], Depends(get_sessoes)],
) -> uuid.UUID:
    if credenciais is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, SEM_LOGIN)
    async with sessoes() as sessao:
        usuario = await RepositorioContas(sessao).pelo_token(credenciais.credentials)
    if usuario is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, SEM_LOGIN)
    return usuario


Usuario = Annotated[uuid.UUID, Depends(get_usuario)]
Sessoes = Annotated[async_sessionmaker[AsyncSession], Depends(get_sessoes)]
