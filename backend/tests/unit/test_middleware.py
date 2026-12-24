import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    app = create_app(settings)

    async def rota_ok() -> dict[str, str]:
        return {"ok": "sim"}

    async def rota_que_quebra() -> None:
        raise RuntimeError("detalhe interno que não pode vazar")

    app.add_api_route("/teste", rota_ok)
    app.add_api_route("/quebra", rota_que_quebra)
    return app


def _logs_de_requisicao(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == "app.requisicao"]


def test_toda_resposta_tem_request_id(app: FastAPI) -> None:
    response = TestClient(app).get("/teste")

    assert len(response.headers["x-request-id"]) == 32


def test_request_id_valido_de_quem_chama_e_mantido(app: FastAPI) -> None:
    response = TestClient(app).get("/teste", headers={"X-Request-ID": "meu-id-12345"})

    assert response.headers["x-request-id"] == "meu-id-12345"


@pytest.mark.parametrize("recebido", ["curto", "tem espaco e <script>", "x" * 65])
def test_request_id_invalido_e_trocado(app: FastAPI, recebido: str) -> None:
    response = TestClient(app).get("/teste", headers={"X-Request-ID": recebido})

    assert response.headers["x-request-id"] != recebido
    assert len(response.headers["x-request-id"]) == 32


def test_loga_a_requisicao_sem_a_query_string(
    app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    response = TestClient(app).get("/teste?cpf=12345678900")

    [registro] = _logs_de_requisicao(caplog)
    assert registro.path == "/teste"  # type: ignore[attr-defined]
    assert registro.status == 200  # type: ignore[attr-defined]
    assert registro.request_id == response.headers["x-request-id"]  # type: ignore[attr-defined]
    assert "12345678900" not in f"{registro.getMessage()} {vars(registro)}"


def test_health_nao_polui_o_log(app: FastAPI, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)

    TestClient(app).get("/health")

    assert _logs_de_requisicao(caplog) == []


def test_erro_nao_tratado_vira_500_sem_vazar_detalhe(
    app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    response = TestClient(app, raise_server_exceptions=False).get("/quebra")

    assert response.status_code == 500
    corpo = response.json()
    assert "detalhe interno" not in response.text
    assert len(corpo["request_id"]) == 32
    registros = _logs_de_requisicao(caplog)
    assert any(r.exc_info for r in registros), "a exceção precisa ir pro log (e pro Sentry)"
    assert any(getattr(r, "status", None) == 500 for r in registros)
