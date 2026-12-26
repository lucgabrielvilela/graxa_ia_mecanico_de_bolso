"""Monta o agente completo a partir da configuração: um lugar só para a API e os scripts."""

from typing import Any

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Checkpointer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.orchestrator.grafo import EstadoConversa, criar_orquestrador
from app.agents.subagents.diagnostico import criar_subagente_diagnostico
from app.core.config import Settings
from app.services.embeddings import criar_servico_embeddings
from app.services.llm import ServicoLLM, criar_servico_llm
from app.services.memoria_do_carro import MemoriaDoCarro
from app.tools import buscar_conhecimento, diagnosticar, salvar_carro

Agente = CompiledStateGraph[EstadoConversa, None, EstadoConversa, EstadoConversa]


def criar_buscador(
    settings: Settings, sessoes: async_sessionmaker[AsyncSession]
) -> buscar_conhecimento.BuscadorConhecimento:
    return buscar_conhecimento.BuscadorConhecimento(
        criar_servico_embeddings(settings),
        sessoes,
        limite=settings.rag_resultados,
        similaridade_minima=settings.rag_similaridade_minima,
    )


def montar_agente(
    settings: Settings,
    sessoes: async_sessionmaker[AsyncSession],
    checkpointer: Checkpointer | Any,
    *,
    llm: ServicoLLM | None = None,
    buscador: buscar_conhecimento.Buscador | None = None,
) -> Agente:
    """Orquestrador + subagente de diagnóstico + ferramentas, ligados ao Gemini e ao banco.

    As avaliações passam o próprio `llm` (com freio de cota) e o próprio `buscador`
    (com texto malicioso no meio); o resto do agente é o mesmo que vai para produção.
    """
    llm = llm or criar_servico_llm(settings)
    buscador = buscador or criar_buscador(settings, sessoes)
    memoria = MemoriaDoCarro(sessoes)
    subagente = criar_subagente_diagnostico(
        llm,
        [buscar_conhecimento.criar_ferramenta(buscador), salvar_carro.criar_ferramenta(memoria)],
    )
    return criar_orquestrador(
        llm,
        [diagnosticar.criar_ferramenta(subagente, memoria)],
        memoria,
        checkpointer=checkpointer,
    )
