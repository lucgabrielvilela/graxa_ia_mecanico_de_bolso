"""Ponto de entrada da API.

Rodar com a factory, para a configuração ser lida ao subir e não ao importar:
    uvicorn app.main:create_app --factory
"""

from fastapi import FastAPI

from app.api.health import router as health_router
from app.core.config import Settings, load_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    app = FastAPI(title="Graxa.ia", version="0.1.0")
    app.state.settings = settings
    app.include_router(health_router)
    return app
