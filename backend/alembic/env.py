"""Ambiente do Alembic, assíncrono (asyncpg)."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from app.agents.checkpointer import incluir_no_alembic
from app.core.config import load_settings
from app.repositories.database import url_do_asyncpg
from app.repositories.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _database_url() -> str:
    # Os testes passam a URL direto; no resto, vem de DATABASE_URL
    url = config.attributes.get("database_url")
    return str(url) if url else str(load_settings().database_url)


def _run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        include_name=incluir_no_alembic,  # tabelas do checkpointer ficam de fora
    )
    with context.begin_transaction():
        context.run_migrations()


async def _run_async_migrations() -> None:
    url, ssl = url_do_asyncpg(_database_url())
    engine = create_async_engine(url, connect_args=ssl)
    async with engine.connect() as connection:
        await connection.run_sync(_run_migrations)
    await engine.dispose()


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(_run_async_migrations())
