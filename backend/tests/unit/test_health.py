import pytest
from fastapi.testclient import TestClient

from app.core import config
from app.core.config import ConfigError, Settings
from app.main import create_app


def test_health_responde_ok(settings: Settings) -> None:
    client = TestClient(create_app(settings))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_app_guarda_a_configuracao(settings: Settings) -> None:
    assert create_app(settings).state.settings is settings


def test_app_nao_sobe_sem_configuracao(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr("app.main.load_settings", lambda: config.load_settings(env_file=None))

    with pytest.raises(ConfigError, match="DATABASE_URL"):
        create_app()
