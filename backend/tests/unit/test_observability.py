from typing import Any

import pytest
import sentry_sdk
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core import observability
from app.core.config import Settings
from app.main import create_app


class _Captura:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] | None = None

    def __call__(self, **kwargs: Any) -> object:
        self.kwargs = kwargs
        return object()


@pytest.fixture
def sentry_init(monkeypatch: pytest.MonkeyPatch) -> _Captura:
    captura = _Captura()
    monkeypatch.setattr(sentry_sdk, "init", captura)
    return captura


@pytest.fixture
def langfuse_cls(monkeypatch: pytest.MonkeyPatch) -> _Captura:
    captura = _Captura()
    monkeypatch.setattr(observability, "Langfuse", captura)
    return captura


def test_sentry_desligado_sem_dsn(settings: Settings, sentry_init: _Captura) -> None:
    assert observability.init_sentry(settings) is False
    assert sentry_init.kwargs is None


def test_sentry_liga_sem_coletar_dado_pessoal(settings: Settings, sentry_init: _Captura) -> None:
    com_dsn = settings.model_copy(
        update={"sentry_dsn": SecretStr("https://chave@o1.ingest.sentry.io/1")}
    )

    assert observability.init_sentry(com_dsn) is True

    assert sentry_init.kwargs is not None
    assert sentry_init.kwargs["dsn"] == "https://chave@o1.ingest.sentry.io/1"
    assert sentry_init.kwargs["environment"] == "test"
    coleta = sentry_init.kwargs["data_collection"]
    assert coleta["user_info"] is False
    assert coleta["http_bodies"] == []
    assert coleta["stack_frame_variables"] is False
    assert coleta["gen_ai"] == {"inputs": False, "outputs": False}


def test_langfuse_desligado_sem_chaves(settings: Settings, langfuse_cls: _Captura) -> None:
    assert observability.create_langfuse(settings) is None
    assert langfuse_cls.kwargs is None


def test_langfuse_liga_com_as_chaves(settings: Settings, langfuse_cls: _Captura) -> None:
    com_chaves = settings.model_copy(
        update={
            "langfuse_public_key": "pk-lf-teste",
            "langfuse_secret_key": SecretStr("sk-lf-teste"),
            "langfuse_sample_rate": 0.2,
        }
    )

    assert observability.create_langfuse(com_chaves) is not None

    assert langfuse_cls.kwargs is not None
    assert langfuse_cls.kwargs["public_key"] == "pk-lf-teste"
    assert langfuse_cls.kwargs["secret_key"] == "sk-lf-teste"
    assert langfuse_cls.kwargs["environment"] == "test"
    assert langfuse_cls.kwargs["sample_rate"] == 0.2


def test_app_manda_os_traces_pendentes_ao_desligar(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    class LangfuseFalso:
        desligado = False

        def shutdown(self) -> None:
            self.desligado = True

    falso = LangfuseFalso()
    monkeypatch.setattr("app.main.create_langfuse", lambda _: falso)

    with TestClient(create_app(settings)):
        assert not falso.desligado

    assert falso.desligado


def test_callback_do_langfuse(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    captura = _Captura()
    monkeypatch.setattr(observability, "CallbackHandler", captura)
    com_chave = settings.model_copy(update={"langfuse_public_key": "pk-lf-teste"})

    assert observability.callback_langfuse(None, com_chave) is None
    assert captura.kwargs is None
    assert observability.callback_langfuse(object(), com_chave) is not None  # type: ignore[arg-type]
    assert captura.kwargs == {"public_key": "pk-lf-teste"}
