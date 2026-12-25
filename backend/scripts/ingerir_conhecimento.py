"""Leva os textos de knowledge/ para o pgvector (só recalcula o que mudou):
uv run python -m scripts.ingerir_conhecimento
uv run python -m scripts.ingerir_conhecimento --buscar "pedal do freio mole"
"""

import argparse
import asyncio
import logging
import sys

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import load_settings
from app.domain.conhecimento import carregar_base
from app.repositories.database import create_engine
from app.services.embeddings import criar_servico_embeddings
from app.services.ingestao_conhecimento import PASTA_CONHECIMENTO, ingerir
from app.services.llm import ErroLLM
from app.tools.buscar_conhecimento import BuscadorConhecimento


async def main(consulta: str | None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    settings = load_settings()
    gerador = criar_servico_embeddings(settings)
    engine = create_engine(settings)
    sessoes = async_sessionmaker(engine, expire_on_commit=False)
    try:
        base = carregar_base(PASTA_CONHECIMENTO)
        resultado = await ingerir(base, gerador, sessoes, settings.embedding_model)
        print(
            f"{len(base)} textos: {resultado.calculados} trechos calculados, "
            f"{resultado.iguais} iguais, {resultado.removidos} removidos"
        )
        if consulta:
            buscador = BuscadorConhecimento(
                gerador, sessoes, limite=settings.rag_resultados, similaridade_minima=0
            )
            print(f"\nBusca: {consulta!r} (mínimo para entrar: {settings.rag_similaridade_minima})")
            for t in await buscador.buscar(consulta):
                marca = "ok" if t.similaridade >= settings.rag_similaridade_minima else "--"
                print(f"  {marca} {t.similaridade:.3f}  {t.titulo} ({t.secao})")
    except ErroLLM as erro:
        print(f"Falhou: {type(erro).__name__}: {erro}")
        return 1
    finally:
        await engine.dispose()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--buscar", metavar="TEXTO", help="testa uma busca depois da ingestão")
    sys.exit(asyncio.run(main(parser.parse_args().buscar)))
