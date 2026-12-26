"""Postgres + pgvector de verdade, num container criado para os testes (precisa do Docker)."""

import asyncio
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

IMAGEM_POSTGRES = "pgvector/pgvector:pg17"
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if "tests/integration" in item.path.as_posix():
            item.add_marker(pytest.mark.integration)


def pytest_asyncio_loop_factories(
    config: pytest.Config, item: pytest.Item
) -> Mapping[str, Callable[[], asyncio.AbstractEventLoop]]:
    # O psycopg assíncrono (checkpointer) não roda no ProactorEventLoop, o padrão do
    # Windows. No Linux o SelectorEventLoop já é o padrão: não muda nada no CI.
    return {"selector": asyncio.SelectorEventLoop}


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    with PostgresContainer(IMAGEM_POSTGRES, driver="asyncpg") as postgres:
        yield postgres.get_connection_url()


@pytest.fixture(scope="session")
def alembic_config(database_url: str) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.attributes["database_url"] = database_url
    return cfg


@pytest.fixture(scope="session")
def migrated_database_url(database_url: str, alembic_config: Config) -> str:
    command.upgrade(alembic_config, "head")
    return database_url
