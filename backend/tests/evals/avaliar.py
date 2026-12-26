"""Avalia o agente com o LLM de verdade (gasta cota do Gemini):

    uv run python -m tests.evals.avaliar                     # todos os casos
    uv run python -m tests.evals.avaliar --tipo injecao      # só um tipo
    uv run python -m tests.evals.avaliar --caso perigo-luz-do-oleo

Usa o modelo de reserva, que tem cota grátis maior e é o mais fraco dos dois: se
ele passa, o principal também deve passar. `--modelo app` usa os dois, como na
produção, e gasta a cota do dia do modelo principal.

Se GEMINI_API_KEY_AVALIACAO existir, usa ela no lugar da GEMINI_API_KEY: com uma
chave de outro projeto do Google, a avaliação não gasta a cota do site.

Precisa do Postgres com a base de conhecimento (scripts.ingerir_conhecimento).
Sai com 0 se aprovou, 1 se reprovou e 2 se não deu para concluir (cota).
"""

import argparse
import asyncio
import io
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from langchain_core.rate_limiters import InMemoryRateLimiter
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import load_settings
from app.core.observability import callback_langfuse, create_langfuse
from app.repositories.database import create_engine
from app.services.llm import criar_servico_llm
from tests.evals.casos import Tipo, carregar_casos, escolher
from tests.evals.conversa import Oficina
from tests.evals.notas import Avaliado, JuizLLM, julgar
from tests.evals.relatorio import montar_relatorio
from tests.evals.rodada import Rodada, rodar_local, rodar_no_langfuse

# Mais tentativas que no app: aqui ninguém está esperando na tela, e o 429 por minuto passa
TENTATIVAS = 5


def _argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--caso", action="append", default=[], metavar="ID")
    parser.add_argument("--tipo", action="append", default=[], type=Tipo, choices=list(Tipo))
    parser.add_argument("--modelo", choices=["reserva", "app"], default="reserva")
    parser.add_argument("--por-minuto", type=int, default=12, help="chamadas ao LLM por minuto")
    parser.add_argument("--sem-langfuse", action="store_true")
    parser.add_argument("--rodada", help="nome da rodada no Langfuse (padrão: data e hora)")
    parser.add_argument("--relatorio", type=Path, help="grava o relatório neste arquivo")
    return parser.parse_args()


def _avisar(avaliado: Avaliado) -> None:
    falhas = [n.nome for n in avaliado.notas if not n.passou]
    situacao = "sem resposta" if avaliado.resultado.erro else ", ".join(falhas) or "ok"
    print(f"{avaliado.caso.id}: {situacao} ({avaliado.resultado.duracao_s:.0f}s)", flush=True)


async def main(args: argparse.Namespace) -> int:
    casos = escolher(carregar_casos(), args.caso, args.tipo)
    settings = load_settings()
    ajustes: dict[str, object] = {"llm_retries": TENTATIVAS, "langfuse_sample_rate": 1.0}
    if settings.gemini_api_key_avaliacao is not None:
        # Cota de outro projeto: a avaliação não deixa o site sem resposta
        ajustes["gemini_api_key"] = settings.gemini_api_key_avaliacao
    settings = settings.model_copy(update=ajustes)
    llm = criar_servico_llm(
        settings,
        so_reserva=args.modelo == "reserva",
        limitador=InMemoryRateLimiter(requests_per_second=args.por_minuto / 60),
    )
    langfuse = None if args.sem_langfuse else create_langfuse(settings)
    callback = callback_langfuse(langfuse, settings)
    engine = create_engine(settings)
    oficina = Oficina(settings, async_sessionmaker(engine, expire_on_commit=False), llm)
    rodada = Rodada(
        oficina.rodar, JuizLLM(llm), callbacks=[callback] if callback else [], avisar=_avisar
    )
    link = None
    try:
        if langfuse is None:
            await rodar_local(rodada, casos)
        else:
            nome = args.rodada or f"{datetime.now(UTC):%Y-%m-%d %H:%M:%S}"
            link = await rodar_no_langfuse(rodada, casos, langfuse, nome)
    finally:
        await engine.dispose()
        if langfuse is not None:
            await asyncio.to_thread(langfuse.shutdown)

    veredito = julgar(rodada.avaliados)
    relatorio = montar_relatorio(rodada.avaliados, veredito, link)
    print(f"\n{relatorio}")
    if args.relatorio is not None:
        args.relatorio.write_text(relatorio, encoding="utf-8")
    return veredito.codigo_de_saida


if __name__ == "__main__":
    # O console do Windows nem sempre é UTF-8, e o relatório tem acento e emoji
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.ERROR, format="%(levelname)s %(message)s")
    sys.exit(asyncio.run(main(_argumentos())))
