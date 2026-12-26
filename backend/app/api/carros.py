"""Carros salvos e histórico de diagnósticos do usuário (RF01, RF05)."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.api.deps import Sessoes, Usuario
from app.domain.models import CausaProvavel
from app.domain.risco import NivelRisco
from app.repositories.carros import RepositorioCarros

router = APIRouter(prefix="/api", tags=["carros"])


class CarroResposta(BaseModel):
    id: uuid.UUID
    marca: str
    modelo: str
    ano: int
    km: int | None


class DiagnosticoResposta(BaseModel):
    id: uuid.UUID
    carro_id: uuid.UUID
    carro: str
    sintoma: str
    nivel_risco: NivelRisco
    causas: list[CausaProvavel]
    conversa_id: str | None
    criado_em: datetime


@router.get("/carros")
async def listar_carros(usuario: Usuario, sessoes: Sessoes) -> list[CarroResposta]:
    async with sessoes() as sessao:
        carros = await RepositorioCarros(sessao).listar(usuario)
    return [CarroResposta(id=c.id, **c.carro.model_dump()) for c in carros]


@router.get("/historico")
async def historico(
    usuario: Usuario,
    sessoes: Sessoes,
    carro_id: uuid.UUID | None = None,
    limite: int = Query(default=20, ge=1, le=100),
) -> list[DiagnosticoResposta]:
    async with sessoes() as sessao:
        diagnosticos = await RepositorioCarros(sessao).historico(
            usuario, carro_id=carro_id, limite=limite
        )
    return [
        DiagnosticoResposta(
            id=d.id,
            carro_id=d.carro_id,
            carro=d.carro,
            sintoma=d.sintoma,
            nivel_risco=d.risco,
            causas=list(d.causas),
            conversa_id=d.conversa_id,
            criado_em=d.criado_em,
        )
        for d in diagnosticos
    ]
