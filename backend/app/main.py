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

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.agents.checkpointer import criar_checkpointer
from app.agents.montagem import Agente, montar_agente
from app.api.carros import router as carros_router
from app.api.conversas import router as conversas_router
from app.api.health import router as health_router
from app.api.middleware import RequestContextMiddleware, erro_interno
from app.api.sessao import router as sessao_router
from app.core.config import Settings, load_settings
from app.core.logs import configure_logging
from app.core.observability import VERSAO, callback_langfuse, create_langfuse, init_sentry
from app.repositories.database import create_engine
from app.services.limites import Limites

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    agente: Agente | None = None,
    checkpointer: Any = None,
) -> FastAPI:
    """Monta o app. Os testes passam `agente` e `checkpointer` prontos (LLM falso, em memória)."""
    settings = settings or load_settings()
    configure_logging(settings)
    init_sentry(settings)
    langfuse = create_langfuse(settings)
    engine = create_engine(settings)
    sessoes = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as pilha:
            if app.state.agente is None and settings.gemini_api_key is not None:
                # A conversa fica no Postgres: sobrevive ao Render dormir e reiniciar
                app.state.checkpointer = await pilha.enter_async_context(
                    criar_checkpointer(settings)
                )
                app.state.agente = montar_agente(settings, sessoes, app.state.checkpointer)
            elif app.state.agente is None:
                logger.warning("Chat desligado: GEMINI_API_KEY não definida")
            try:
                yield
            finally:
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
    return app
