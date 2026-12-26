"""Roda o subagente de diagnóstico com o Gemini e o banco de verdade, no terminal:
uv run python -m scripts.verificar_diagnostico "meu carro faz barulho ao frear"
uv run python -m scripts.verificar_diagnostico --auto "luz do óleo acendeu"

Responde às perguntas do agente pelo teclado (número da opção ou texto livre);
com --auto, escolhe sempre a primeira opção. Cria um usuário de teste no banco.
"""

import argparse
import asyncio
import logging
import sys
import uuid
from typing import Any

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.agents.subagents.diagnostico import criar_subagente_diagnostico, diagnostico_do_estado
from app.core.config import load_settings
from app.repositories.database import create_engine
from app.repositories.models import User
from app.services.embeddings import criar_servico_embeddings
from app.services.llm import ErroLLM, criar_servico_llm
from app.services.memoria_do_carro import MemoriaDoCarro
from app.tools import buscar_conhecimento, salvar_carro
from app.tools.config import config_da_conversa


def _responder(pergunta: dict[str, Any], automatico: bool) -> str:
    print(f"\nAGENTE: {pergunta['pergunta']}")
    opcoes = pergunta["opcoes"]
    for numero, opcao in enumerate(opcoes, start=1):
        print(f"  {numero}. {opcao}")
    if automatico:
        resposta = opcoes[0] if opcoes else "não sei dizer"
        print(f"VOCÊ (auto): {resposta}")
        return str(resposta)
    texto = input("VOCÊ: ").strip()
    if texto.isdigit() and 1 <= int(texto) <= len(opcoes):
        return str(opcoes[int(texto) - 1])
    return texto


async def main(sintoma: str, automatico: bool) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    settings = load_settings()
    engine = create_engine(settings)
    sessoes = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessoes.begin() as sessao:
            usuario = User()
            sessao.add(usuario)
        buscador = buscar_conhecimento.BuscadorConhecimento(
            criar_servico_embeddings(settings),
            sessoes,
            limite=settings.rag_resultados,
            similaridade_minima=settings.rag_similaridade_minima,
        )
        subagente = criar_subagente_diagnostico(
            criar_servico_llm(settings),
            [
                buscar_conhecimento.criar_ferramenta(buscador),
                salvar_carro.criar_ferramenta(MemoriaDoCarro(sessoes)),
            ],
            checkpointer=InMemorySaver(),
        )
        config = config_da_conversa(usuario.id, str(uuid.uuid4()))
        print(f"VOCÊ: {sintoma}")
        entrada: Any = {"messages": [HumanMessage(sintoma)]}
        while True:
            estado = await subagente.ainvoke(entrada, config)
            pausas = estado.get("__interrupt__")
            if not pausas:
                break
            entrada = Command(resume=_responder(pausas[0].value, automatico))

        for mensagem in estado["messages"]:
            for chamada in getattr(mensagem, "tool_calls", []):
                print(f"  [ferramenta] {chamada['name']}")
        diagnostico = diagnostico_do_estado(estado)
        if diagnostico is None:
            motivo = "limite de passos" if estado.get("limite_atingido") else "sem conclusão"
            print(f"\nSem diagnóstico ({motivo}). Última fala: {estado['messages'][-1].text}")
            return 1
        print(f"\nRISCO: {diagnostico.nivel_risco.rotulo}")
        for causa in diagnostico.causas:
            print(f"- {causa.nome} ({causa.confianca}): {causa.explicacao}")
            print(f"  Mecânico verifica: {causa.o_que_o_mecanico_verifica}")
    except ErroLLM as erro:
        print(f"Falhou: {type(erro).__name__}: {erro}")
        return 1
    finally:
        await engine.dispose()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sintoma", help="o que o carro está fazendo, em palavras simples")
    parser.add_argument("--auto", action="store_true", help="responde sempre a primeira opção")
    argumentos = parser.parse_args()
    sys.exit(asyncio.run(main(argumentos.sintoma, argumentos.auto)))
