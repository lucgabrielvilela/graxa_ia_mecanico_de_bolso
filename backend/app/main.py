"""Ponto de entrada da API.

Rodar com a factory, para a configuração ser lida ao subir e não ao importar:
    uvicorn app.main:create_app --factory
"""

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.agents.checkpointer import criar_checkpointer
from app.agents.montagem import (
    Agente,
    criar_busca_de_oficinas,
    criar_busca_de_precos,
    montar_agente,
)
from app.api.carros import router as carros_router
from app.api.conversas import router as conversas_router
from app.api.health import router as health_router
from app.api.middleware import RequestContextMiddleware, erro_interno
from app.api.oficinas import router as oficinas_router
from app.api.orcamentos import Leitor
from app.api.orcamentos import router as orcamentos_router
from app.api.precos import router as precos_router
from app.api.sessao import router as sessao_router
from app.core.config import Settings, load_settings
from app.core.logs import configure_logging
from app.core.observability import VERSAO, callback_langfuse, create_langfuse, init_sentry
from app.repositories.database import create_engine
from app.services.conferencia import ConferenciaDeOrcamento
from app.services.leitor_orcamento import LeitorDeOrcamento
from app.services.limites import Limites
from app.services.llm import criar_servico_llm
from app.services.oficinas import BuscaDeOficinas
from app.services.precos import BuscaDePrecos

logger = logging.getLogger(__name__)


def criar_leitor(settings: Settings) -> LeitorDeOrcamento | None:
    """O leitor de fotos usa o mesmo Gemini do chat, com mais espaço na resposta."""
    if settings.gemini_api_key is None:
        return None
    maior = settings.model_copy(
        update={"llm_max_output_tokens": settings.orcamento_max_output_tokens}
    )
    return LeitorDeOrcamento(criar_servico_llm(maior))


def create_app(  # noqa: PLR0913 (as peças trocáveis são só nomeadas)
    settings: Settings | None = None,
    *,
    agente: Agente | None = None,
    checkpointer: Any = None,
    oficinas: BuscaDeOficinas | None = None,
    precos: BuscaDePrecos | None = None,
    leitor: Leitor | None = None,
) -> FastAPI:
    """Monta o app. Os testes passam o agente, o checkpointer e as buscas prontos (sem rede)."""
    settings = settings or load_settings()
    configure_logging(settings)
    init_sentry(settings)
    langfuse = create_langfuse(settings)
    engine = create_engine(settings)
    sessoes = async_sessionmaker(engine, expire_on_commit=False)
    # Um cliente HTTP só para o OpenStreetMap e o Tavily, reaproveitando as conexões
    http = httpx.AsyncClient()
    oficinas = oficinas or criar_busca_de_oficinas(settings, sessoes, http)
    precos = precos or criar_busca_de_precos(settings, sessoes, http)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as pilha:
            if app.state.agente is None and settings.gemini_api_key is not None:
                # A conversa fica no Postgres: sobrevive ao Render dormir e reiniciar
                app.state.checkpointer = await pilha.enter_async_context(
                    criar_checkpointer(settings)
                )
                app.state.agente = montar_agente(
                    settings, sessoes, app.state.checkpointer, oficinas=oficinas, precos=precos
                )
            elif app.state.agente is None:
                logger.warning("Chat desligado: GEMINI_API_KEY não definida")
            try:
                yield
            finally:
                await http.aclose()
                await engine.dispose()
                if langfuse is not None:
                    langfuse.shutdown()  # manda os traces que ainda estão na fila

    app = FastAPI(title="Graxa.ia", version=VERSAO, lifespan=lifespan)
    travas: dict[uuid.UUID, asyncio.Lock] = {}
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessoes = sessoes
    app.state.langfuse = langfuse
    app.state.callback_langfuse = callback_langfuse(langfuse, settings)
    app.state.limites = Limites(sessoes, settings)
    app.state.agente = agente
    app.state.checkpointer = checkpointer
    app.state.oficinas = oficinas
    app.state.precos = precos
    app.state.leitor = leitor or criar_leitor(settings)
    app.state.conferencia = ConferenciaDeOrcamento(sessoes, precos, app.state.limites.preco_global)
    # Uma mensagem por vez em cada conversa (o servidor roda num processo só)
    app.state.travas = travas

    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origens,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.add_exception_handler(Exception, erro_interno)
    app.include_router(health_router)
    app.include_router(sessao_router)
    app.include_router(conversas_router)
    app.include_router(carros_router)
    app.include_router(oficinas_router)
    app.include_router(precos_router)
    app.include_router(orcamentos_router)
    return app
