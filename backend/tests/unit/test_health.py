import pytest
from fastapi.testclient import TestClient

from app.api.health import ReadinessCheck, get_readiness_check
from app.core import config
from app.core.config import ConfigError, Settings
from app.main import create_app


def _client_com_banco(settings: Settings, *, banco_ok: bool) -> TestClient:
    app = create_app(settings)

    def check_falso() -> ReadinessCheck:
        async def check() -> bool:
            return banco_ok

        return check

    app.dependency_overrides[get_readiness_check] = check_falso
    return TestClient(app)


def test_health_responde_ok(settings: Settings) -> None:
    client = TestClient(create_app(settings))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_com_banco_respondendo(settings: Settings) -> None:
    response = _client_com_banco(settings, banco_ok=True).get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_ready_sem_banco_responde_503(settings: Settings) -> None:
    response = _client_com_banco(settings, banco_ok=False).get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "indisponivel", "database": "indisponivel"}


def test_app_guarda_a_configuracao(settings: Settings) -> None:
    assert create_app(settings).state.settings is settings


def test_app_nao_sobe_sem_configuracao(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr("app.main.load_settings", lambda: config.load_settings(env_file=None))

    with pytest.raises(ConfigError, match="DATABASE_URL"):
        create_app()
