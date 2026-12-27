"""Limpa o banco (contadores velhos, cache vencido, contas paradas):
uv run python -m scripts.limpar_banco

Roda toda madrugada pelo GitHub Actions (.github/workflows/limpeza.yml).
"""

import asyncio
import logging
import sys

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.agents.checkpointer import criar_checkpointer
from app.core.config import load_settings
from app.repositories.database import create_engine
from app.services.limpeza import Limpeza


async def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    settings = load_settings()
    engine = create_engine(settings)
    try:
        async with criar_checkpointer(settings) as checkpointer:
            limpeza = Limpeza(
                async_sessionmaker(engine, expire_on_commit=False), settings, checkpointer
            )
            r = await limpeza.rodar()
    finally:
        await engine.dispose()
    print(
        f"Apagados: {r.contadores} contadores, {r.cache} respostas em cache, "
        f"{r.contas} contas paradas ({r.conversas} conversas)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
