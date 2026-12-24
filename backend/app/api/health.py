"""Rotas de saúde.

/health: o processo está vivo.
/ready: o app consegue atender, ou seja, o banco responde. O Render usa
essa rota para saber se o deploy deu certo.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel

from app.repositories.database import database_is_ready

router = APIRouter(tags=["saúde"])

ReadinessCheck = Callable[[], Awaitable[bool]]


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ReadyResponse(BaseModel):
    status: Literal["ok", "indisponivel"]
    database: Literal["ok", "indisponivel"]


def get_readiness_check(request: Request) -> ReadinessCheck:
    engine = request.app.state.engine

    async def check() -> bool:
        return await database_is_ready(engine)

    return check


@router.get("/health")
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get(
    "/ready",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadyResponse}},
)
async def ready(
    response: Response,
    check: Annotated[ReadinessCheck, Depends(get_readiness_check)],
) -> ReadyResponse:
    if await check():
        return ReadyResponse(status="ok", database="ok")
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadyResponse(status="indisponivel", database="indisponivel")
