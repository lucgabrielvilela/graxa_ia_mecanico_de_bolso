"""Conversa com o Graxa.ia no terminal: orquestrador, Gemini, banco e checkpointer de verdade.
uv run python -m scripts.conversar
uv run python -m scripts.conversar --auto "barulho ao frear, é um uno 2012" "obrigado!"

Sem mensagens, abre um chat (linha vazia sai). Com mensagens e --auto, manda
uma por uma e responde às perguntas do agente com a primeira opção.
Cria um usuário de teste no banco a cada execução.
"""

import argparse
import asyncio
import logging
import sys
import uuid
from typing import Any

from langchain_core.messages import HumanMessage
from langgraph.types import Command
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.agents.checkpointer import criar_checkpointer
from app.agents.orchestrator.grafo import criar_orquestrador, resposta_do_estado
from app.agents.subagents.diagnostico import criar_subagente_diagnostico
from app.core.config import load_settings
from app.repositories.database import create_engine
from app.repositories.models import User
from app.services.embeddings import criar_servico_embeddings
from app.services.llm import criar_servico_llm
from app.services.memoria_do_carro import MemoriaDoCarro
from app.tools import buscar_conhecimento, diagnosticar, salvar_carro
from app.tools.config import config_da_conversa


def _responder(pergunta: dict[str, Any], automatico: bool) -> str:
    print(f"\nGRAXA (pergunta): {pergunta['pergunta']}")
    opcoes = pergunta["opcoes"]
    for numero, opcao in enumerate(opcoes, start=1):
        print(f"  {numero}. {opcao}")
    if automatico:
        resposta = str(opcoes[0]) if opcoes else "não sei dizer"
        print(f"VOCÊ (auto): {resposta}")
        return resposta
    texto = input("VOCÊ: ").strip()
    if texto.isdigit() and 1 <= int(texto) <= len(opcoes):
        return str(opcoes[int(texto) - 1])
    return texto


async def main(mensagens: list[str], automatico: bool) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    settings = load_settings()
    engine = create_engine(settings)
    sessoes = async_sessionmaker(engine, expire_on_commit=False)
    llm = criar_servico_llm(settings)
    memoria = MemoriaDoCarro(sessoes)
    buscador = buscar_conhecimento.BuscadorConhecimento(
        criar_servico_embeddings(settings),
        sessoes,
        limite=settings.rag_resultados,
        similaridade_minima=settings.rag_similaridade_minima,
    )
    subagente = criar_subagente_diagnostico(
        llm,
        [buscar_conhecimento.criar_ferramenta(buscador), salvar_carro.criar_ferramenta(memoria)],
    )
    try:
        async with sessoes.begin() as sessao:
            usuario = User()
            sessao.add(usuario)
        async with criar_checkpointer(settings) as checkpointer:
            grafo = criar_orquestrador(
                llm,
                [diagnosticar.criar_ferramenta(subagente, memoria)],
                memoria,
                checkpointer=checkpointer,
            )
            config = config_da_conversa(usuario.id, str(uuid.uuid4()))
            fila = list(mensagens)
            while True:
                if fila or mensagens:
                    texto = fila.pop(0) if fila else ""
                else:
                    texto = (await asyncio.to_thread(input, "\nVOCÊ: ")).strip()
                if not texto:
                    break
                if mensagens:
                    print(f"\nVOCÊ: {texto}")
                entrada: Any = {"messages": [HumanMessage(texto)]}
                while True:
                    estado = await grafo.ainvoke(entrada, config)
                    pausas = estado.get("__interrupt__")
                    if not pausas:
                        break
                    entrada = Command(resume=_responder(pausas[0].value, automatico))
                resposta = resposta_do_estado(estado)
                if resposta is None:
                    print("Sem resposta final (erro de programação).")
                    return 1
                if resposta.alerta:
                    print(f"\n!! ALERTA: {resposta.alerta}")
                risco = resposta.nivel_risco.rotulo if resposta.nivel_risco else "-"
                print(f"\nGRAXA [{resposta.origem} | risco: {risco}]:\n{resposta.texto}")
        historico = await memoria.historico(usuario.id)
        print(f"\nHistórico salvo: {len(historico)} diagnóstico(s)")
    finally:
        await engine.dispose()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mensagens", nargs="*", help="mensagens para mandar em sequência")
    parser.add_argument("--auto", action="store_true", help="responde sempre a primeira opção")
    argumentos = parser.parse_args()
    # O psycopg assíncrono (checkpointer) não roda no ProactorEventLoop do Windows
    fabrica = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    sys.exit(asyncio.run(main(argumentos.mensagens, argumentos.auto), loop_factory=fabrica))
