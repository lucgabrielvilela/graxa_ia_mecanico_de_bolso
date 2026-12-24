import json
import logging
import sys

import pytest

from app.core.config import Settings
from app.core.logs import (
    NOME_HANDLER,
    JsonFormatter,
    RequestIdFilter,
    configure_logging,
    request_id_var,
)


def _registro(mensagem: str = "oi", **extra: object) -> logging.LogRecord:
    registro = logging.makeLogRecord({"name": "teste", "levelname": "INFO", "msg": mensagem})
    for chave, valor in extra.items():
        setattr(registro, chave, valor)
    RequestIdFilter().filter(registro)
    return registro


def test_json_tem_campos_basicos_e_extras() -> None:
    token = request_id_var.set("abc12345")
    try:
        linha = JsonFormatter().format(_registro("pedido recebido", status=200))
    finally:
        request_id_var.reset(token)

    dados = json.loads(linha)
    assert dados["message"] == "pedido recebido"
    assert dados["level"] == "INFO"
    assert dados["request_id"] == "abc12345"
    assert dados["status"] == 200
    assert "ts" in dados


def test_json_inclui_a_excecao() -> None:
    try:
        raise ValueError("falhou")
    except ValueError:
        registro = _registro()
        registro.exc_info = sys.exc_info()

    dados = json.loads(JsonFormatter().format(registro))

    assert "ValueError: falhou" in dados["exception"]


def test_request_id_fica_vazio_fora_de_uma_requisicao() -> None:
    assert _registro().request_id is None  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("ambiente", "formatter_esperado"),
    [("production", JsonFormatter), ("development", logging.Formatter)],
)
def test_formato_depende_do_ambiente(
    settings: Settings, ambiente: str, formatter_esperado: type[logging.Formatter]
) -> None:
    configure_logging(settings.model_copy(update={"environment": ambiente, "log_level": "DEBUG"}))

    nossos = [h for h in logging.getLogger().handlers if h.get_name() == NOME_HANDLER]
    assert len(nossos) == 1
    assert type(nossos[0].formatter) is formatter_esperado
    assert logging.getLogger().level == logging.DEBUG


def test_configurar_de_novo_nao_duplica_handler(settings: Settings) -> None:
    configure_logging(settings)
    configure_logging(settings)

    nossos = [h for h in logging.getLogger().handlers if h.get_name() == NOME_HANDLER]
    assert len(nossos) == 1
