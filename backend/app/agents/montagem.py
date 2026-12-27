"""Monta o agente completo a partir da configuração: um lugar só para a API e os scripts."""

from typing import Any

import httpx
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Checkpointer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.orchestrator.grafo import EstadoConversa, criar_orquestrador
from app.agents.subagents.diagnostico import criar_subagente_diagnostico
from app.core.config import Settings
from app.services.embeddings import criar_servico_embeddings
from app.services.limites import Limites
from app.services.llm import ServicoLLM, criar_servico_llm
from app.services.mapa import ClienteMapa
from app.services.memoria_do_carro import MemoriaDoCarro
from app.services.oficinas import BuscaDeOficinas
from app.services.precos import BuscaDePrecos, ClienteTavily
from app.tools import (
    buscar_conhecimento,
    buscar_oficinas,
    buscar_preco_peca,
    diagnosticar,
    precos_locais,
    salvar_carro,
)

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


def criar_busca_de_oficinas(
    settings: Settings, sessoes: async_sessionmaker[AsyncSession], http: httpx.AsyncClient
) -> BuscaDeOficinas:
    return BuscaDeOficinas(ClienteMapa(http, settings), sessoes, settings)


def criar_busca_de_precos(
    settings: Settings, sessoes: async_sessionmaker[AsyncSession], http: httpx.AsyncClient
) -> BuscaDePrecos:
    return BuscaDePrecos(ClienteTavily(http, settings), sessoes, settings)


def montar_agente(  # noqa: PLR0913 (as peças trocáveis são só nomeadas)
    settings: Settings,
    sessoes: async_sessionmaker[AsyncSession],
    checkpointer: Checkpointer | Any,
    *,
    llm: ServicoLLM | None = None,
    buscador: buscar_conhecimento.Buscador | None = None,
    oficinas: buscar_oficinas.Busca | None = None,
    precos: buscar_preco_peca.Busca | None = None,
) -> Agente:
    """Orquestrador + subagente de diagnóstico + ferramentas, ligados ao Gemini e ao banco.

    As avaliações passam o próprio `llm` (com freio de cota) e o próprio `buscador`
    (com texto malicioso no meio); o resto do agente é o mesmo que vai para produção.
    """
    llm = llm or criar_servico_llm(settings)
    buscador = buscador or criar_buscador(settings, sessoes)
    # Sem cliente de fora (scripts, avaliação): o processo é curto, o cliente morre junto
    if oficinas is None or precos is None:
        http = httpx.AsyncClient()
        oficinas = oficinas or criar_busca_de_oficinas(settings, sessoes, http)
        precos = precos or criar_busca_de_precos(settings, sessoes, http)
    memoria = MemoriaDoCarro(sessoes)
    subagente = criar_subagente_diagnostico(
        llm,
        [buscar_conhecimento.criar_ferramenta(buscador), salvar_carro.criar_ferramenta(memoria)],
    )
    return criar_orquestrador(
        llm,
        [
            diagnosticar.criar_ferramenta(subagente, memoria),
            buscar_oficinas.criar_ferramenta(oficinas),
            precos_locais.criar_ferramenta(sessoes),
            buscar_preco_peca.criar_ferramenta(precos, Limites(sessoes, settings).preco_global),
        ],
        memoria,
        checkpointer=checkpointer,
    )
