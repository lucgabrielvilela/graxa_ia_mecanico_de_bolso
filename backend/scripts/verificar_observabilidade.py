"""Manda um trace de teste pro Langfuse e um evento de teste pro Sentry.

Serve para conferir se as chaves do .env funcionam:
    uv run python -m scripts.verificar_observabilidade
"""

import sys

import sentry_sdk

from app.core.config import load_settings
from app.core.observability import create_langfuse, init_sentry


def verificar_langfuse() -> bool:
    langfuse = create_langfuse(load_settings())
    if langfuse is None:
        print("Langfuse: desligado (faltam as chaves no .env)")
        return False
    if not langfuse.auth_check():
        print("Langfuse: as chaves foram recusadas")
        return False

    with langfuse.start_as_current_observation(
        name="verificacao-observabilidade",
        input={"mensagem": "teste de fumaça do Graxa.ia"},
    ) as span:
        span.update(output={"status": "ok"})
        trace_id = langfuse.get_current_trace_id()
    langfuse.flush()
    print(f"Langfuse: trace enviado -> {langfuse.get_trace_url(trace_id=trace_id)}")
    return True


def verificar_sentry() -> bool:
    if not init_sentry(load_settings()):
        print("Sentry: desligado (falta SENTRY_DSN no .env)")
        return False
    evento = sentry_sdk.capture_message("Teste de fumaça do Graxa.ia", level="info")
    sentry_sdk.flush(timeout=10)
    print(f"Sentry: evento enviado (id {evento})")
    return True


if __name__ == "__main__":
    resultados = [verificar_langfuse(), verificar_sentry()]
    sys.exit(0 if all(resultados) else 1)
