"""Rota da leitura de orçamento por foto, com o leitor falso: nada vai para o Gemini."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from app.api.orcamentos import (
    COTA_DA_LEITURA,
    FOTO_VAZIA,
    ILEGIVEL,
    LEITURA_FORA_DO_AR,
    NAO_E_ORCAMENTO,
    TIPO_ERRADO,
)
from app.core.config import Settings
from app.domain.orcamento import OrcamentoLido
from app.main import create_app, criar_leitor
from app.services.leitor_orcamento import ErroDeLeitura, LeitorDeOrcamento, Motivo
from app.services.llm import CotaEsgotada, LLMIndisponivel

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
LIDO = OrcamentoLido.model_validate(
    {
        "e_orcamento": True,
        "itens": [
            {"descricao": "Pastilha tel 87 99812-3307", "tipo": "peca", "valor_total": 189.9}
        ],
        "cidade": "Garanhuns",
    }
)


@dataclass
class LeitorFalso:
    erro: Exception | None = None
    fotos: list[tuple[int, str]] = field(default_factory=list)

    async def ler(self, foto: bytes, tipo: str) -> OrcamentoLido:
        self.fotos.append((len(foto), tipo))
        if self.erro is not None:
            raise self.erro
        return LIDO


def _settings(url: str, **campos: Any) -> Settings:
    padrao: dict[str, Any] = {
        "database_url": url,
        "environment": "test",
        "limite_contas_por_ip": 10_000,
    }
    return Settings(**(padrao | campos))


@pytest.fixture
async def montar(migrated_database_url: str) -> AsyncIterator[Any]:
    abertos: list[httpx.AsyncClient] = []

    async def fabrica(leitor: LeitorFalso | None, **campos: Any) -> httpx.AsyncClient:
        settings = _settings(migrated_database_url, limite_leituras_global=10_000, **campos)
        app = create_app(settings, leitor=leitor)
        cliente = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://teste")
        cliente.app = app  # type: ignore[attr-defined]
        abertos.append(cliente)
        return cliente

    yield fabrica
    for cliente in abertos:
        await cliente.aclose()
        await cliente.app.state.engine.dispose()  # type: ignore[attr-defined]


async def _entrar(cliente: httpx.AsyncClient) -> dict[str, str]:
    resposta = await cliente.post("/api/sessao")
    assert resposta.status_code == 201, resposta.text
    return {"Authorization": f"Bearer {resposta.json()['token']}"}


async def _mandar(
    cliente: httpx.AsyncClient, foto: bytes | AsyncIterator[bytes], **extra: Any
) -> httpx.Response:
    cabecalhos = await _entrar(cliente) | {"Content-Type": "image/jpeg"} | extra.pop("headers", {})
    return await cliente.post("/api/orcamentos/leitura", content=foto, headers=cabecalhos, **extra)


async def test_le_a_foto_e_devolve_os_itens_mascarados(montar: Any) -> None:
    leitor = LeitorFalso()
    cliente = await montar(leitor)

    resposta = await _mandar(cliente, JPEG)

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["itens"][0]["descricao"] == "Pastilha tel [telefone]"
    assert corpo["cidade"] == "Garanhuns"
    assert leitor.fotos == [(len(JPEG), "image/jpeg")]


async def test_foto_grande_demais_e_recusada_antes_de_ler(montar: Any) -> None:
    leitor = LeitorFalso()
    cliente = await montar(leitor, orcamento_foto_max_bytes=100_000)

    pelo_tamanho = await _mandar(cliente, JPEG + b"0" * 100_000)

    async def em_pedacos() -> AsyncIterator[bytes]:
        yield JPEG
        yield b"0" * 100_000

    sem_tamanho = await _mandar(cliente, em_pedacos())

    assert pelo_tamanho.status_code == 413
    assert "passou de 0,1 MB" in pelo_tamanho.json()["detail"]
    assert sem_tamanho.status_code == 413
    assert leitor.fotos == []


@pytest.mark.parametrize(
    ("foto", "codigo", "mensagem"),
    [
        (b"", 422, FOTO_VAZIA),
        (b"%PDF-1.7 nao e foto", 415, TIPO_ERRADO),
        (b"GIF89a....", 415, TIPO_ERRADO),
    ],
)
async def test_foto_invalida(montar: Any, foto: bytes, codigo: int, mensagem: str) -> None:
    cliente = await montar(LeitorFalso())

    resposta = await _mandar(cliente, foto)

    assert resposta.status_code == codigo
    assert resposta.json()["detail"] == mensagem


@pytest.mark.parametrize(
    ("erro", "codigo", "mensagem"),
    [
        (ErroDeLeitura(Motivo.NAO_E_ORCAMENTO), 422, NAO_E_ORCAMENTO),
        (ErroDeLeitura(Motivo.ILEGIVEL), 422, ILEGIVEL),
        (CotaEsgotada("429"), 503, COTA_DA_LEITURA),
        (LLMIndisponivel("caiu"), 503, LEITURA_FORA_DO_AR),
    ],
)
async def test_erros_da_leitura(montar: Any, erro: Exception, codigo: int, mensagem: str) -> None:
    cliente = await montar(LeitorFalso(erro=erro))

    resposta = await _mandar(cliente, JPEG)

    assert resposta.status_code == codigo
    assert resposta.json()["detail"] == mensagem


async def test_sem_leitor_a_leitura_esta_fora_do_ar(montar: Any) -> None:
    cliente = await montar(None)

    resposta = await _mandar(cliente, JPEG)

    assert resposta.status_code == 503
    assert resposta.json()["detail"] == LEITURA_FORA_DO_AR


async def test_limite_de_leituras_por_conta(montar: Any) -> None:
    cliente = await montar(LeitorFalso(), limite_leituras_por_conta=1)
    login = await _entrar(cliente)
    cabecalhos = login | {"Content-Type": "image/jpeg"}

    codigos = [
        (
            await cliente.post("/api/orcamentos/leitura", content=JPEG, headers=cabecalhos)
        ).status_code
        for _ in range(2)
    ]

    assert codigos == [200, 429]


async def test_pede_login(montar: Any) -> None:
    cliente = await montar(LeitorFalso())

    assert (await cliente.post("/api/orcamentos/leitura", content=JPEG)).status_code == 401


def test_criar_leitor_so_com_a_chave(migrated_database_url: str) -> None:
    assert criar_leitor(_settings(migrated_database_url)) is None
    com_chave = _settings(migrated_database_url, gemini_api_key=SecretStr("AQ.teste"))
    assert isinstance(criar_leitor(com_chave), LeitorDeOrcamento)
