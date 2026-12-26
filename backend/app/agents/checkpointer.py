"""Checkpointer do LangGraph no Postgres: a memória de curto prazo de cada conversa.

Guarda o estado do grafo a cada passo, por conversa (thread_id). Assim a pausa
de uma pergunta sobrevive ao servidor dormir ou reiniciar (o Render dorme).

As tabelas são do próprio LangGraph, que cria e migra com setup(). O Alembic
ignora essas tabelas (ver TABELAS_DO_CHECKPOINTER em alembic/env.py).

No Windows, o psycopg assíncrono só roda no SelectorEventLoop (no Linux e no
Docker não muda nada).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.core.config import Settings

TABELAS_DO_CHECKPOINTER = frozenset(
    {"checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations"}
)


def incluir_no_alembic(nome: str | None, tipo: str, _pais: object) -> bool:
    """Filtro do Alembic: as tabelas do checkpointer não são das nossas migrações."""
    return not (tipo == "table" and nome in TABELAS_DO_CHECKPOINTER)


def url_do_psycopg(url: str) -> str:
    """O SQLAlchemy usa 'postgresql+asyncpg://'; o psycopg quer 'postgresql://'."""
    esquema, separador, resto = url.partition("://")
    if not separador:
        raise ValueError("DATABASE_URL sem esquema")
    return f"{esquema.split('+')[0]}://{resto}"


@asynccontextmanager
async def criar_checkpointer(settings: Settings) -> AsyncIterator[AsyncPostgresSaver]:
    """Abre a conexão, cria ou migra as tabelas do checkpointer e entrega o saver."""
    async with AsyncPostgresSaver.from_conn_string(
        url_do_psycopg(str(settings.database_url))
    ) as saver:
        await saver.setup()
        yield saver
