"""Ponto de entrada da API.

Rodar com a factory, para a configuração ser lida ao subir e não ao importar:
    uvicorn app.main:create_app --factory
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.middleware import RequestContextMiddleware, erro_interno
from app.core.config import Settings, load_settings
from app.core.logs import configure_logging
from app.core.observability import VERSAO, create_langfuse, init_sentry
from app.repositories.database import create_engine


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings)
    init_sentry(settings)
    langfuse = create_langfuse(settings)
    engine = create_engine(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await engine.dispose()
            if langfuse is not None:
                langfuse.shutdown()  # manda os traces que ainda estão na fila

    app = FastAPI(title="Graxa.ia", version=VERSAO, lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.langfuse = langfuse
    app.add_middleware(RequestContextMiddleware)
    app.add_exception_handler(Exception, erro_interno)
    app.include_router(health_router)
    return app
