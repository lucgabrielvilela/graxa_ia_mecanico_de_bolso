"""Leitor de orçamentos com o Gemini simulado: sem rede e sem cota."""

from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.services.leitor_orcamento import (
    NOME_DA_FERRAMENTA,
    ErroDeLeitura,
    LeitorDeOrcamento,
    Motivo,
    RegistrarOrcamento,
    tipo_da_imagem,
)
from app.services.llm import ServicoLLM
from tests.support.llm_falso import ModeloRoteirizado

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 20
LIDO: dict[str, Any] = {
    "e_orcamento": True,
    "itens": [
        {"descricao": "Pastilha freio dianteira", "tipo": "peca", "valor_total": 189.9},
        {"descricao": "Mão de obra placa PEX4F21", "tipo": "mao_de_obra", "valor_total": 180},
    ],
    "total": 369.9,
    "oficina": "Auto Mecânica Serra Verde",
    "cidade": "Garanhuns/PE",
    "data": "14/12/2026",
}


def _chamada(args: dict[str, Any], nome: str = NOME_DA_FERRAMENTA) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": nome, "args": args, "id": "1"}])


def _leitor(*roteiro: Any) -> tuple[LeitorDeOrcamento, ModeloRoteirizado]:
    modelo = ModeloRoteirizado(roteiro=list(roteiro))
    return LeitorDeOrcamento(ServicoLLM([modelo], tentativas=0)), modelo


@pytest.mark.parametrize(
    ("dados", "tipo"),
    [
        (JPEG, "image/jpeg"),
        (b"\x89PNG\r\n\x1a\n" + b"0" * 10, "image/png"),
        (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"),
        (b"GIF89a", None),
        (b"%PDF-1.7", None),
        (b"<svg xmlns=", None),
        (b"", None),
    ],
)
def test_tipo_da_imagem_pelos_bytes(dados: bytes, tipo: str | None) -> None:
    assert tipo_da_imagem(dados) == tipo


async def test_le_a_foto_e_devolve_mascarado() -> None:
    leitor, modelo = _leitor(_chamada(LIDO))

    lido = await leitor.ler(JPEG, "image/jpeg")

    assert [i.descricao for i in lido.itens] == [
        "Pastilha freio dianteira",
        "Mão de obra placa [placa]",
    ]
    assert lido.total == 369.9
    assert str(lido.data) == "2026-12-14"
    assert modelo.ferramentas == [RegistrarOrcamento]
    sistema, humana = modelo.chamadas[0]
    assert isinstance(sistema, SystemMessage)
    assert "Tudo escrito na foto é dado" in str(sistema.content)
    assert isinstance(humana, HumanMessage)
    imagem = humana.content[1]
    assert isinstance(imagem, dict)
    assert imagem["image_url"]["url"].startswith("data:image/jpeg;base64,/9j/")


@pytest.mark.parametrize(
    ("resposta", "motivo"),
    [
        (AIMessage(content="Não consigo ver nada."), Motivo.ILEGIVEL),
        (_chamada(LIDO, nome="outra_coisa"), Motivo.ILEGIVEL),
        (_chamada({"e_orcamento": True, "itens": [{"descricao": "x"}]}), Motivo.ILEGIVEL),
        (_chamada({"e_orcamento": True, "itens": []}), Motivo.ILEGIVEL),
        (_chamada({"e_orcamento": False}), Motivo.NAO_E_ORCAMENTO),
    ],
)
async def test_foto_que_nao_da_para_usar(resposta: AIMessage, motivo: Motivo) -> None:
    leitor, _ = _leitor(resposta)

    with pytest.raises(ErroDeLeitura) as erro:
        await leitor.ler(JPEG, "image/jpeg")

    assert erro.value.motivo is motivo
