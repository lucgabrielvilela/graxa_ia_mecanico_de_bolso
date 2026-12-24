from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_ready_com_banco_real(migrated_database_url: str) -> None:
    settings = Settings(database_url=migrated_database_url, environment="test")

    with TestClient(create_app(settings)) as client:
        response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_ready_com_banco_fora_do_ar() -> None:
    # Porta 1 em localhost: ninguém escuta, a conexão é recusada na hora
    settings = Settings(
        database_url="postgresql+asyncpg://graxa:graxa@127.0.0.1:1/graxa", environment="test"
    )

    with TestClient(create_app(settings)) as client:
        response = client.get("/ready")

    assert response.status_code == 503
