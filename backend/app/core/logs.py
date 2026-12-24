"""Logs estruturados.

Em produção cada linha é um JSON (o Render guarda e dá pra filtrar); em
desenvolvimento sai texto legível. Toda linha leva o request_id da requisição,
o mesmo que volta no cabeçalho X-Request-ID e vai pro Sentry.
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from app.core.config import Settings

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# Atributos que todo LogRecord tem; o que sobrar veio de extra={...}
_ATRIBUTOS_PADRAO = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "request_id"}


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        dados: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", None),
        }
        dados |= {k: v for k, v in vars(record).items() if k not in _ATRIBUTOS_PADRAO}
        if record.exc_info:
            dados["exception"] = self.formatException(record.exc_info)
        return json.dumps(dados, ensure_ascii=False, default=str)


NOME_HANDLER = "graxa"
FORMATO_TEXTO = "%(asctime)s %(levelname)-7s %(name)s [%(request_id)s] %(message)s"


def configure_logging(settings: Settings) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(RequestIdFilter())
    if settings.environment == "production":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter(FORMATO_TEXTO))

    handler.set_name(NOME_HANDLER)

    # Troca só o nosso handler: chamar de novo não duplica as linhas
    raiz = logging.getLogger()
    for antigo in [h for h in raiz.handlers if h.get_name() == NOME_HANDLER]:
        raiz.removeHandler(antigo)
    raiz.addHandler(handler)
    raiz.setLevel(settings.log_level)

    # O log de acesso do Uvicorn repetiria o nosso (que já tem request_id e duração)
    logging.getLogger("uvicorn.access").disabled = True
