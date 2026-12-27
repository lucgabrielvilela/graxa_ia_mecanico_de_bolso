"""Limpeza periódica do banco: roda pelo GitHub Actions (scripts.limpar_banco).

O banco grátis do Neon é pequeno, e a demo cria uma conta por aparelho. A limpeza
apaga o que não serve mais:
- contadores de uso de mais de uma semana;
- respostas guardadas do OpenStreetMap e do Tavily que já venceram;
- contas sem uso há `dias_conta_parada` dias, com conversas, carros, histórico e
  orçamentos (cascata) e o estado das conversas no checkpointer. É também a regra de
  retenção da política de privacidade: dado parado não fica guardado à toa.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.repositories.cache import RepositorioCache
from app.repositories.contas import RepositorioContadores, RepositorioContas, RepositorioConversas
from app.services.limites import DIAS_GUARDADOS

logger = logging.getLogger(__name__)

# Contas apagadas por rodada: a limpeza não segura o banco por muito tempo
LOTE = 500


class Checkpointer(Protocol):
    async def adelete_thread(self, thread_id: str) -> None: ...


@dataclass(frozen=True)
class Relatorio:
    contadores: int
    cache: int
    contas: int
    conversas: int


def _agora() -> datetime:
    return datetime.now(UTC)


class Limpeza:
    def __init__(
        self,
        sessoes: async_sessionmaker[AsyncSession],
        settings: Settings,
        checkpointer: Checkpointer | None = None,
        agora: Callable[[], datetime] = _agora,
    ) -> None:
        self._sessoes = sessoes
        self._settings = settings
        self._checkpointer = checkpointer
        self._agora = agora

    async def rodar(self) -> Relatorio:
        agora = self._agora()
        hoje: date = agora.date()
        async with self._sessoes.begin() as sessao:
            contadores = await RepositorioContadores(sessao).apagar_antes_de(
                hoje - timedelta(days=DIAS_GUARDADOS)
            )
            cache = await RepositorioCache(sessao).apagar_vencidos(agora)
        contas, conversas = await self._apagar_contas_paradas(
            agora - timedelta(days=self._settings.dias_conta_parada)
        )
        relatorio = Relatorio(
            contadores=contadores, cache=cache, contas=contas, conversas=conversas
        )
        logger.info("Limpeza do banco", extra={"relatorio": relatorio.__dict__})
        return relatorio

    async def _apagar_contas_paradas(self, corte: datetime) -> tuple[int, int]:
        async with self._sessoes() as sessao:
            paradas = await RepositorioContas(sessao).paradas_desde(corte, LOTE)
            conversas = [c for u in paradas for c in await RepositorioConversas(sessao).ids(u)]
        # O estado das conversas fica nas tabelas do checkpointer, fora da cascata
        if self._checkpointer is not None:
            for conversa in conversas:
                await self._checkpointer.adelete_thread(str(conversa))
        async with self._sessoes.begin() as sessao:
            repositorio = RepositorioContas(sessao)
            for usuario in paradas:
                await repositorio.apagar(usuario)
        return len(paradas), len(conversas)
