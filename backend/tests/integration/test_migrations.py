import asyncio

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Connection, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.agents.checkpointer import incluir_no_alembic
from app.repositories.models import Base


async def _consultar(url: str, sql: str) -> set[str]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            return {linha[0] for linha in await conn.execute(text(sql))}
    finally:
        await engine.dispose()


def _tabelas(url: str) -> set[str]:
    sql = "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
    return asyncio.run(_consultar(url, sql))


def _extensoes(url: str) -> set[str]:
    return asyncio.run(_consultar(url, "SELECT extname FROM pg_extension"))


def test_migracao_cria_pgvector_e_tabelas(migrated_database_url: str) -> None:
    assert "vector" in _extensoes(migrated_database_url)
    assert {"users", "cars", "diagnoses", "knowledge_chunks", "alembic_version"} <= _tabelas(
        migrated_database_url
    )


def test_modelos_batem_com_as_migracoes(migrated_database_url: str) -> None:
    """Se alguém mudar models.py e esquecer a migração, este teste falha."""

    def diferencas(conn: Connection) -> list[object]:
        contexto = MigrationContext.configure(conn, opts={"include_name": incluir_no_alembic})
        return list(compare_metadata(contexto, Base.metadata))

    async def comparar() -> list[object]:
        engine = create_async_engine(migrated_database_url)
        try:
            async with engine.connect() as conn:
                return await conn.run_sync(diferencas)
        finally:
            await engine.dispose()

    assert asyncio.run(comparar()) == []


def test_migracao_e_reversivel(migrated_database_url: str, alembic_config: Config) -> None:
    command.downgrade(alembic_config, "base")
    assert {"users", "cars", "diagnoses", "knowledge_chunks"}.isdisjoint(
        _tabelas(migrated_database_url)
    )

    command.upgrade(alembic_config, "head")
    assert {"users", "cars"} <= _tabelas(migrated_database_url)
