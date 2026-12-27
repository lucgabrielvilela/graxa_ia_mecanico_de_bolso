"""Conexão com o Postgres."""

from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import Settings

TEMPO_LIMITE_CONEXAO_S = 5
# Parâmetros da URL que o libpq (e o psycopg) entende e o asyncpg recusa
_SO_DO_LIBPQ = {"sslmode", "channel_binding"}


def url_do_asyncpg(url: str) -> tuple[str, dict[str, Any]]:
    """A URL do Neon como o asyncpg aceita, e o SSL que ela pedia.

    O Neon entrega "postgresql://...?sslmode=require&channel_binding=require". O
    asyncpg quer o esquema "postgresql+asyncpg" e não conhece sslmode nem
    channel_binding: o SSL vai em connect_args. O psycopg do checkpointer usa a URL
    original, que ele entende.
    """
    partes = urlsplit(url)
    esquema = "postgresql+asyncpg" if partes.scheme in {"postgres", "postgresql"} else partes.scheme
    parametros = parse_qsl(partes.query, keep_blank_values=True)
    sslmode = dict(parametros).get("sslmode")
    resto = urlencode([(k, v) for k, v in parametros if k not in _SO_DO_LIBPQ])
    extra: dict[str, Any] = {}
    if sslmode not in {None, "disable", "allow", "prefer"}:
        extra["ssl"] = "require"
    return urlunsplit(partes._replace(scheme=esquema, query=resto)), extra


def create_engine(settings: Settings) -> AsyncEngine:
    """Cria o pool de conexões. Não conecta ainda: a primeira conexão é sob demanda."""
    url, ssl = url_do_asyncpg(str(settings.database_url))
    return create_async_engine(
        url,
        # O Neon suspende o banco parado: testa a conexão antes de usar
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args={"timeout": TEMPO_LIMITE_CONEXAO_S} | ssl,
    )


async def database_is_ready(engine: AsyncEngine) -> bool:
    """True se o banco responde a uma consulta simples."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, TimeoutError):
        return False
    return True
