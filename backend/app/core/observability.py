"""Sentry (erros) e Langfuse (rastreio do agente).

Os dois são opcionais: sem as chaves, o app sobe normal e só avisa no log.
"""

import logging

import sentry_sdk
from langfuse import Langfuse
from langfuse.langchain import CallbackHandler

from app.core.config import Settings

logger = logging.getLogger(__name__)

VERSAO = "0.1.0"

# O que o Sentry NÃO coleta: o usuário manda sintoma, foto de orçamento e
# localização, que podem ter dado pessoal (RNF05). Só stack trace e contexto técnico.
SENTRY_DATA_COLLECTION: dict[str, object] = {
    "user_info": False,
    "http_bodies": [],
    "cookies": {"mode": "off"},
    "url_query_params": {"mode": "off"},
    "stack_frame_variables": False,
    "database_query_data": False,
    "gen_ai": {"inputs": False, "outputs": False},
}


def init_sentry(settings: Settings) -> bool:
    if settings.sentry_dsn is None:
        logger.warning("Sentry desligado: SENTRY_DSN não definido")
        return False

    sentry_sdk.init(
        dsn=settings.sentry_dsn.get_secret_value(),
        environment=settings.environment,
        release=f"graxa-ia-backend@{VERSAO}",
        traces_sample_rate=settings.sentry_traces_sample_rate,
        data_collection=SENTRY_DATA_COLLECTION,  # type: ignore[arg-type]
    )
    return True


def create_langfuse(settings: Settings) -> Langfuse | None:
    if not settings.langfuse_enabled or settings.langfuse_secret_key is None:
        logger.warning("Langfuse desligado: LANGFUSE_PUBLIC_KEY/LANGFUSE_SECRET_KEY não definidas")
        return None

    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key.get_secret_value(),
        base_url=str(settings.langfuse_base_url),
        environment=settings.environment,
        release=VERSAO,
        sample_rate=settings.langfuse_sample_rate,
    )


def callback_langfuse(langfuse: Langfuse | None, settings: Settings) -> CallbackHandler | None:
    """Callback que manda cada passo do agente (LLM, ferramentas, subagente) para o Langfuse.

    Vai na config de cada execução do grafo: {"callbacks": [handler]}.
    """
    if langfuse is None:
        return None
    return CallbackHandler(public_key=settings.langfuse_public_key)
