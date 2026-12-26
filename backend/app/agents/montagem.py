"""Monta o agente completo a partir da configuração: um lugar só para a API e os scripts."""

from typing import Any

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Checkpointer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.orchestrator.grafo import EstadoConversa, criar_orquestrador
from app.agents.subagents.diagnostico import criar_subagente_diagnostico
from app.core.config import Settings
from app.services.embeddings import criar_servico_embeddings
from app.services.llm import criar_servico_llm
from app.services.memoria_do_carro import MemoriaDoCarro
from app.tools import buscar_conhecimento, diagnosticar, salvar_carro

Agente = CompiledStateGraph[EstadoConversa, None, EstadoConversa, EstadoConversa]


def montar_agente(
    settings: Settings,
    sessoes: async_sessionmaker[AsyncSession],
    checkpointer: Checkpointer | Any,
) -> Agente:
    """Orquestrador + subagente de diagnóstico + ferramentas, ligados ao Gemini e ao banco."""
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
    return criar_orquestrador(
        llm,
        [diagnosticar.criar_ferramenta(subagente, memoria)],
        memoria,
        checkpointer=checkpointer,
    )
