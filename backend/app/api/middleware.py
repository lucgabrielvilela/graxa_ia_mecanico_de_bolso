"""Middleware de contexto da requisição: request_id, log de acesso e erro 500."""

import logging
import re
import time
import uuid

import sentry_sdk
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logs import request_id_var

logger = logging.getLogger("app.requisicao")

HEADER_REQUEST_ID = "x-request-id"
# Só aceita o ID de quem chama se for curto e sem caracteres estranhos
_REQUEST_ID_VALIDO = re.compile(r"^[A-Za-z0-9-]{8,64}$")
# Rotas que o Render chama o tempo todo: não poluem o log
_ROTAS_SILENCIOSAS = frozenset({"/health", "/ready"})


def _request_id_da_requisicao(scope: Scope) -> str:
    for nome, valor in scope.get("headers", []):
        if nome == HEADER_REQUEST_ID.encode():
            recebido = bytes(valor).decode("latin-1")
            if _REQUEST_ID_VALIDO.fullmatch(recebido):
                return recebido
    return uuid.uuid4().hex


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _request_id_da_requisicao(scope)
        scope.setdefault("state", {})["request_id"] = request_id
        token = request_id_var.set(request_id)
        sentry_sdk.set_tag("request_id", request_id)

        status_code = 500
        inicio = time.perf_counter()

        async def send_com_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers", []))
                headers.append((HEADER_REQUEST_ID.encode(), request_id.encode()))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_com_request_id)
        except Exception:
            logger.exception("erro não tratado")
            raise
        finally:
            caminho = scope["path"]
            nivel = logging.DEBUG if caminho in _ROTAS_SILENCIOSAS else logging.INFO
            # Só o caminho, sem a query string, que pode ter dado pessoal
            logger.log(
                nivel,
                "%s %s %s",
                scope["method"],
                caminho,
                status_code,
                extra={
                    "method": scope["method"],
                    "path": caminho,
                    "status": status_code,
                    "duration_ms": round((time.perf_counter() - inicio) * 1000, 1),
                },
            )
            request_id_var.reset(token)


async def erro_interno(request: Request, _: Exception) -> JSONResponse:
    """Resposta do erro 500: sem detalhe interno, com o ID para achar no log e no Sentry."""
    return JSONResponse(
        status_code=500,
        content={
            "erro": "Erro interno. Tente de novo em instantes.",
            "request_id": getattr(request.state, "request_id", None),
        },
    )
