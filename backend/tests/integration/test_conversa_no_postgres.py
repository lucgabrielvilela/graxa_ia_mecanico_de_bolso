"""Conversa salva no Postgres de verdade: o checkpointer e a memória do carro juntos.

O caso que importa: o agente para numa pergunta, o servidor reinicia (o Render
dorme) e a resposta do usuário continua a conversa de onde parou.
"""

import uuid
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.agents.checkpointer import TABELAS_DO_CHECKPOINTER, criar_checkpointer
from app.agents.orchestrator.grafo import criar_orquestrador, resposta_do_estado
from app.agents.orchestrator.respostas import Origem
from app.agents.subagents.diagnostico import CONCLUIR, criar_subagente_diagnostico
from app.core.config import Settings
from app.domain.risco import NivelRisco
from app.repositories.models import User
from app.services.llm import ServicoLLM
from app.services.memoria_do_carro import MemoriaDoCarro
from app.tools import diagnosticar, salvar_carro
from app.tools.config import config_da_conversa
from tests.support.llm_falso import ModeloRoteirizado

CAUSA = {
    "nome": "Pastilha gasta",
    "explicacao": "A pastilha aperta o disco para o carro parar.",
    "confianca": "alta",
    "o_que_o_mecanico_verifica": "A espessura das pastilhas.",
}
TEXTO_FINAL = (
    "O mais provável é a pastilha gasta. Nível de risco: rode com cuidado. "
    "Leve a um mecânico de confiança."
)


def _ia(nome: str, args: dict[str, Any]) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": nome, "args": args, "id": uuid.uuid4().hex, "type": "tool_call"}],
    )


def _servidor(
    memoria: MemoriaDoCarro, checkpointer: Any, orquestrador: list[Any], subagente: list[Any]
) -> Any:
    """Monta o app do zero, como um processo novo do servidor faria."""
    sub = criar_subagente_diagnostico(
        ServicoLLM([ModeloRoteirizado(roteiro=subagente)], tentativas=0),
        [salvar_carro.criar_ferramenta(memoria)],
    )
    return criar_orquestrador(
        ServicoLLM([ModeloRoteirizado(roteiro=orquestrador)], tentativas=0),
        [diagnosticar.criar_ferramenta(sub, memoria)],
        memoria,
        checkpointer=checkpointer,
    )


async def test_pergunta_sobrevive_ao_servidor_reiniciar(migrated_database_url: str) -> None:
    settings = Settings(database_url=migrated_database_url, environment="test")
    engine = create_async_engine(migrated_database_url)
    sessoes = async_sessionmaker(engine, expire_on_commit=False)
    memoria = MemoriaDoCarro(sessoes)
    async with sessoes.begin() as sessao:
        usuario = User()
        sessao.add(usuario)
    config = config_da_conversa(usuario.id, str(uuid.uuid4()))
    salvar = _ia("salvar_carro", {"marca": "Fiat", "modelo": "Uno", "ano": 2012})
    pergunta = _ia("perguntar_usuario", {"pergunta": "Desde quando?", "opcoes": []})
    concluir = _ia(CONCLUIR, {"causas": [CAUSA], "nivel_risco": "rode_com_cuidado"})
    diagnosticar_ = _ia(diagnosticar.NOME, {"relato": "chiado ao frear"})

    try:
        # Primeiro processo: a conversa para na pergunta
        async with criar_checkpointer(settings) as checkpointer:
            grafo = _servidor(memoria, checkpointer, [diagnosticar_], [salvar, pergunta])
            pausado = await grafo.ainvoke(
                {"messages": [HumanMessage("meu uno faz chiado ao frear")]}, config
            )
            assert pausado["__interrupt__"][0].value["pergunta"] == "Desde quando?"

        # Segundo processo, conexão nova: só o que está no Postgres sobrou
        async with criar_checkpointer(settings) as checkpointer:
            grafo = _servidor(memoria, checkpointer, [TEXTO_FINAL], [concluir])
            final = await grafo.ainvoke(Command(resume="Faz uma semana"), config)

        resposta = resposta_do_estado(final)
        assert resposta is not None
        assert resposta.origem is Origem.AGENTE
        assert resposta.nivel_risco is NivelRisco.CUIDADO
        # O diagnóstico foi para o histórico do carro salvo na mesma conversa
        [registro] = await memoria.historico(usuario.id)
        assert registro.carro == "Fiat Uno 2012"
        assert registro.sintoma == "chiado ao frear"
        assert registro.conversa_id == config["configurable"]["thread_id"]

        async with engine.connect() as conexao:
            tabelas = {
                linha[0]
                for linha in await conexao.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                )
            }
        assert tabelas >= TABELAS_DO_CHECKPOINTER
    finally:
        await engine.dispose()
