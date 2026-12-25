"""Carros e histórico de diagnósticos de cada usuário (RF01, RF05).

Toda consulta filtra pelo usuário: ninguém lê nem grava no carro de outra pessoa.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import Carro, CausaProvavel, Diagnostico
from app.domain.risco import NivelRisco
from app.repositories.models import Car, Diagnosis


@dataclass(frozen=True)
class CarroSalvo:
    id: uuid.UUID
    carro: Carro


@dataclass(frozen=True)
class DiagnosticoSalvo:
    id: uuid.UUID
    carro_id: uuid.UUID
    carro: str
    sintoma: str
    risco: NivelRisco
    causas: tuple[CausaProvavel, ...]
    conversa_id: str | None
    criado_em: datetime


class CarroNaoEncontrado(LookupError):
    """O carro não existe ou é de outro usuário."""


def _para_dominio(car: Car) -> CarroSalvo:
    return CarroSalvo(
        id=car.id, carro=Carro(marca=car.brand, modelo=car.model, ano=car.year, km=car.km)
    )


class RepositorioCarros:
    def __init__(self, sessao: AsyncSession) -> None:
        self._sessao = sessao

    async def listar(self, usuario_id: uuid.UUID) -> list[CarroSalvo]:
        """Carros do usuário, do mais recente para o mais antigo."""
        cars = await self._sessao.scalars(
            select(Car)
            .where(Car.user_id == usuario_id)
            .order_by(Car.updated_at.desc(), Car.created_at.desc())
        )
        return [_para_dominio(car) for car in cars]

    async def criar(self, usuario_id: uuid.UUID, carro: Carro) -> CarroSalvo:
        car = Car(
            user_id=usuario_id, brand=carro.marca, model=carro.modelo, year=carro.ano, km=carro.km
        )
        self._sessao.add(car)
        await self._sessao.flush()
        return _para_dominio(car)

    async def atualizar_km(self, usuario_id: uuid.UUID, carro_id: uuid.UUID, km: int) -> CarroSalvo:
        car = await self._do_usuario(usuario_id, carro_id)
        car.km = km
        await self._sessao.flush()
        return _para_dominio(car)

    async def registrar_diagnostico(
        self,
        usuario_id: uuid.UUID,
        carro_id: uuid.UUID,
        sintoma: str,
        diagnostico: Diagnostico,
        conversa_id: str | None = None,
    ) -> uuid.UUID:
        car = await self._do_usuario(usuario_id, carro_id)
        diagnosis = Diagnosis(
            car_id=car.id,
            conversation_id=conversa_id,
            symptom=sintoma,
            risk=diagnostico.nivel_risco.value,
            causes=[causa.model_dump(mode="json") for causa in diagnostico.causas],
        )
        self._sessao.add(diagnosis)
        await self._sessao.flush()
        return diagnosis.id

    async def historico(
        self, usuario_id: uuid.UUID, *, carro_id: uuid.UUID | None = None, limite: int = 20
    ) -> list[DiagnosticoSalvo]:
        """Diagnósticos do usuário, do mais novo para o mais antigo."""
        consulta = (
            select(Diagnosis, Car)
            .join(Car, Diagnosis.car_id == Car.id)
            .where(Car.user_id == usuario_id)
            .order_by(Diagnosis.created_at.desc(), Diagnosis.id)
            .limit(limite)
        )
        if carro_id is not None:
            consulta = consulta.where(Car.id == carro_id)
        linhas = await self._sessao.execute(consulta)
        return [
            DiagnosticoSalvo(
                id=diagnosis.id,
                carro_id=car.id,
                carro=f"{car.brand} {car.model} {car.year}",
                sintoma=diagnosis.symptom,
                risco=NivelRisco(diagnosis.risk),
                causas=tuple(CausaProvavel.model_validate(c) for c in diagnosis.causes),
                conversa_id=diagnosis.conversation_id,
                criado_em=diagnosis.created_at,
            )
            for diagnosis, car in linhas
        ]

    async def _do_usuario(self, usuario_id: uuid.UUID, carro_id: uuid.UUID) -> Car:
        car = await self._sessao.scalar(
            select(Car).where(Car.id == carro_id, Car.user_id == usuario_id)
        )
        if car is None:
            raise CarroNaoEncontrado(str(carro_id))
        return car
