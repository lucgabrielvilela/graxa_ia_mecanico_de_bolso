"""Conexão com o Postgres."""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import Settings

TEMPO_LIMITE_CONEXAO_S = 5


def create_engine(settings: Settings) -> AsyncEngine:
    """Cria o pool de conexões. Não conecta ainda: a primeira conexão é sob demanda."""
    return create_async_engine(
        str(settings.database_url),
        # O Neon suspende o banco parado: testa a conexão antes de usar
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args={"timeout": TEMPO_LIMITE_CONEXAO_S},
    )


async def database_is_ready(engine: AsyncEngine) -> bool:
    """True se o banco responde a uma consulta simples."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, TimeoutError):
        return False
    return True
