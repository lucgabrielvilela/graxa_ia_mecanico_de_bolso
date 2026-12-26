"""perguntar_usuario e avaliar_risco fora do grafo: validação e formato."""

import pytest
from langchain_core.messages import ToolMessage
from pydantic import ValidationError

from app.domain.risco import NivelRisco, avaliar_risco
from app.tools import avaliar_risco as ferramenta_risco
from app.tools.perguntar_usuario import (
    MAX_RESPOSTA,
    SEM_RESPOSTA,
    EntradaPergunta,
    ler_resposta,
)

# ---------------------------------------------------------------- perguntar_usuario


def test_pergunta_aberta_ou_com_opcoes() -> None:
    assert EntradaPergunta(pergunta="Desde quando?").opcoes == []
    entrada = EntradaPergunta(pergunta="Quando?", opcoes=[" Ao frear ", "Sempre"])
    assert entrada.opcoes == ["Ao frear", "Sempre"]


@pytest.mark.parametrize(
    "campos",
    [
        {"pergunta": "Quando?", "opcoes": ["Só uma"]},
        {"pergunta": "Quando?", "opcoes": ["Sim", "sim"]},
        {"pergunta": "Quando?", "opcoes": ["a", "b", "c", "d", "e", "f"]},
        {"pergunta": "Quando?", "opcoes": ["Sim", ""]},
        {"pergunta": "?"},
    ],
    ids=["uma-opcao", "repetida", "seis-opcoes", "opcao-vazia", "pergunta-curta"],
)
def test_pergunta_invalida(campos: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        EntradaPergunta.model_validate(campos)


def test_le_resposta() -> None:
    assert ler_resposta("  Sim,   ao  frear ") == "Sim, ao frear"
    assert ler_resposta("x" * 2000) == "x" * MAX_RESPOSTA
    assert ler_resposta(None) == ler_resposta("  ") == ler_resposta(7) == SEM_RESPOSTA


# ---------------------------------------------------------------- avaliar_risco


async def _avaliar(**args: object) -> ToolMessage:
    ferramenta = ferramenta_risco.criar_ferramenta()
    chamada = {"name": ferramenta_risco.NOME, "args": args, "id": "1", "type": "tool_call"}
    mensagem = await ferramenta.ainvoke(chamada)
    assert isinstance(mensagem, ToolMessage)
    return mensagem


async def test_perigo_pela_regra_nao_pode_ser_rebaixado() -> None:
    mensagem = await _avaliar(
        relato="o pedal do freio vai até o fundo", nivel_sugerido="pode_rodar"
    )

    assert mensagem.text.splitlines()[0] == "Nível de risco: Pare o carro."
    assert "Freio falhando" in mensagem.text
    assert mensagem.text.endswith(ferramenta_risco.NAO_REBAIXAR)
    assert mensagem.artifact == {
        "nivel": "pare_o_carro",
        "disparado_por_regra": True,
        "sinais": [
            {
                "sinal": "freio_falhando",
                "nivel": "pare_o_carro",
                "descricao": "Freio falhando: o carro pode não parar.",
            }
        ],
    }


async def test_sem_sinais() -> None:
    mensagem = await _avaliar(relato="o rádio não liga")

    assert mensagem.text == f"Nível de risco: Pode rodar.\n{ferramenta_risco.SEM_SINAIS}"
    assert mensagem.artifact["sinais"] == []


async def test_palpite_do_llm_mais_grave_vale() -> None:
    mensagem = await _avaliar(relato="barulho no freio", nivel_sugerido="pare_o_carro")

    assert mensagem.artifact["nivel"] == "pare_o_carro"
    assert mensagem.artifact["disparado_por_regra"] is False
    assert ferramenta_risco.NAO_REBAIXAR not in mensagem.text


def test_formatar_bate_com_o_dominio() -> None:
    avaliacao = avaliar_risco("luz do óleo acendeu", NivelRisco.CUIDADO)

    assert "Luz do óleo acesa" in ferramenta_risco.formatar(avaliacao)


async def test_relato_curto_demais_e_recusado() -> None:
    with pytest.raises(ValidationError):
        await _avaliar(relato="a")
