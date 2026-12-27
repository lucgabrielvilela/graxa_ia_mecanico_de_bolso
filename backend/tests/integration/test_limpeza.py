"""Limpeza do banco no Postgres de verdade."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.domain.orcamento import ItemOrcamento, TipoItem
from app.repositories.cache import RepositorioCache
from app.repositories.contas import RepositorioContadores, RepositorioContas, RepositorioConversas
from app.repositories.models import Budget, Conversation, ExternalCache, UsageCounter, User
from app.repositories.orcamentos import RepositorioOrcamentos
from app.services.limpeza import Limpeza

# Bem no futuro: o que os outros testes deixaram no banco também conta como velho,
# mas as contas criadas aqui são marcadas com datas relativas a este "agora"
AGORA = datetime(2099, 6, 1, 3, tzinfo=UTC)


class CheckpointerFalso:
    def __init__(self) -> None:
        self.apagados: list[str] = []

    async def adelete_thread(self, thread_id: str) -> None:
        self.apagados.append(thread_id)


@pytest.fixture
async def sessoes(migrated_database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(migrated_database_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def _conta(sessoes: async_sessionmaker[AsyncSession], criada: datetime) -> uuid.UUID:
    async with sessoes.begin() as sessao:
        usuario, _ = await RepositorioContas(sessao).criar()
        await sessao.execute(update(User).where(User.id == usuario).values(created_at=criada))
    return usuario


async def _existe(sessoes: async_sessionmaker[AsyncSession], usuario: uuid.UUID) -> bool:
    async with sessoes() as sessao:
        return await sessao.get(User, usuario) is not None


async def test_apaga_o_que_nao_serve_e_guarda_o_que_esta_em_uso(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> None:
    # Bem antiga: a limpeza apaga em lotes, da conta mais velha para a mais nova
    velha = datetime(2000, 1, 1, tzinfo=UTC)
    parada = await _conta(sessoes, velha)
    conversou = await _conta(sessoes, velha)
    conferiu = await _conta(sessoes, velha)
    nova = await _conta(sessoes, AGORA - timedelta(days=2))
    async with sessoes.begin() as sessao:
        conversa_parada = await RepositorioConversas(sessao).criar(parada)
        await sessao.execute(
            update(Conversation).where(Conversation.id == conversa_parada).values(updated_at=velha)
        )
        conversa_viva = await RepositorioConversas(sessao).criar(conversou)
        await sessao.execute(
            update(Conversation)
            .where(Conversation.id == conversa_viva)
            .values(updated_at=AGORA - timedelta(days=1))
        )
        orcamento = await RepositorioOrcamentos(sessao).salvar(
            conferiu,
            cidade="Recife",
            oficina=None,
            data=None,
            itens=[ItemOrcamento(descricao="Pastilha freio", tipo=TipoItem.PECA, valor_total=100)],
        )
        await sessao.execute(
            update(Budget)
            .where(Budget.id == orcamento)
            .values(created_at=AGORA - timedelta(days=3))
        )
        contadores = RepositorioContadores(sessao)
        await contadores.somar("limpeza-velho", date(2099, 5, 1))
        await contadores.somar("limpeza-novo", date(2099, 5, 31))
        guardado = RepositorioCache(sessao)
        await guardado.guardar("limpeza:vencido", {"a": 1}, AGORA, timedelta(hours=-1))
        await guardado.guardar("limpeza:valendo", {"a": 1}, AGORA, timedelta(days=1))
    checkpointer = CheckpointerFalso()
    settings = Settings(database_url=migrated_database_url, environment="test")

    relatorio = await Limpeza(sessoes, settings, checkpointer, agora=lambda: AGORA).rodar()

    assert not await _existe(sessoes, parada)
    assert await _existe(sessoes, conversou)
    assert await _existe(sessoes, conferiu)
    assert await _existe(sessoes, nova)
    assert str(conversa_parada) in checkpointer.apagados
    assert str(conversa_viva) not in checkpointer.apagados
    assert relatorio.contas >= 1
    assert relatorio.conversas >= 1
    async with sessoes() as sessao:
        chaves = set(
            await sessao.scalars(select(UsageCounter.key).where(UsageCounter.key.like("limpeza-%")))
        )
        cache = set(
            await sessao.scalars(
                select(ExternalCache.key).where(ExternalCache.key.like("limpeza:%"))
            )
        )
        orfas = await sessao.scalar(
            select(func.count()).select_from(Conversation).where(Conversation.user_id == parada)
        )
    assert chaves == {"limpeza-novo"}
    assert cache == {"limpeza:valendo"}
    assert orfas == 0


async def test_sem_checkpointer_apaga_so_no_banco(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> None:
    parada = await _conta(sessoes, datetime(2000, 1, 1, tzinfo=UTC))
    settings = Settings(
        database_url=migrated_database_url, environment="test", dias_conta_parada=60
    )

    await Limpeza(sessoes, settings, agora=lambda: AGORA).rodar()

    assert not await _existe(sessoes, parada)
