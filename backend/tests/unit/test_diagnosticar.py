"""Ferramenta diagnosticar com um subagente falso: formato e histórico do carro."""

import uuid
from typing import Any

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.runnables import RunnableLambda
from sqlalchemy.exc import OperationalError

from app.domain.models import Carro, Diagnostico
from app.repositories.carros import CarroNaoEncontrado, CarroSalvo
from app.tools import diagnosticar
from app.tools.config import config_da_conversa

USUARIO = uuid.uuid4()
CARRO_DA_CONVERSA = uuid.uuid4()
DIAGNOSTICO = {
    "causas": [
        {
            "nome": "Pastilha gasta",
            "explicacao": "A pastilha aperta o disco.",
            "confianca": "alta",
            "o_que_o_mecanico_verifica": "A espessura das pastilhas.",
        }
    ],
    "nivel_risco": "rode_com_cuidado",
    "recomenda_mecanico": True,
}


def _carro(nome: str = "Uno") -> CarroSalvo:
    return CarroSalvo(uuid.uuid4(), Carro(marca="Fiat", modelo=nome, ano=2012))


class HistoricoFalso:
    def __init__(self, carros: list[CarroSalvo] | None = None, erro: Exception | None = None):
        self._carros = carros or []
        self._erro = erro
        self.registros: list[tuple[uuid.UUID, str, str | None]] = []

    async def carros(self, usuario_id: uuid.UUID) -> list[CarroSalvo]:
        return self._carros

    async def registrar_diagnostico(
        self,
        usuario_id: uuid.UUID,
        carro_id: uuid.UUID,
        sintoma: str,
        diagnostico: Diagnostico,
        conversa_id: str | None = None,
    ) -> uuid.UUID:
        if self._erro is not None:
            raise self._erro
        self.registros.append((carro_id, sintoma, conversa_id))
        return uuid.uuid4()


def _subagente(*, diagnostico: bool = True, salvou_carro: bool = False) -> RunnableLambda[Any, Any]:
    mensagens: list[Any] = []
    if salvou_carro:
        mensagens.append(
            ToolMessage(
                "Carro salvo",
                tool_call_id="1",
                name="salvar_carro",
                artifact={"id": str(CARRO_DA_CONVERSA)},
            )
        )
    mensagens.append(AIMessage("Não deu para concluir."))
    estado: dict[str, Any] = {"messages": mensagens}
    if diagnostico:
        estado["diagnostico"] = DIAGNOSTICO
    return RunnableLambda(lambda _entrada: estado)


async def _chamar(subagente: RunnableLambda[Any, Any], historico: HistoricoFalso) -> ToolMessage:
    ferramenta = diagnosticar.criar_ferramenta(subagente, historico)
    chamada = {"name": diagnosticar.NOME, "args": {"relato": "chiado ao frear"}, "id": "x"}
    mensagem = await ferramenta.ainvoke(
        {**chamada, "type": "tool_call"}, config=config_da_conversa(USUARIO, "conversa-9")
    )
    assert isinstance(mensagem, ToolMessage)
    return mensagem


def test_formata_o_diagnostico() -> None:
    texto = diagnosticar.formatar(Diagnostico.model_validate(DIAGNOSTICO))

    assert texto.splitlines() == [
        "Diagnóstico pronto. Nível de risco: Rode com cuidado.",
        "1. Pastilha gasta (confiança alta): A pastilha aperta o disco. "
        "O mecânico vai verificar: A espessura das pastilhas.",
    ]


async def test_grava_no_carro_salvo_nesta_conversa() -> None:
    historico = HistoricoFalso(carros=[_carro(), _carro("Palio")])

    mensagem = await _chamar(_subagente(salvou_carro=True), historico)

    assert historico.registros == [(CARRO_DA_CONVERSA, "chiado ao frear", "conversa-9")]
    assert mensagem.text.endswith(diagnosticar.GUARDADO)
    assert mensagem.artifact["carro_id"] == str(CARRO_DA_CONVERSA)
    assert mensagem.artifact["diagnostico"]["nivel_risco"] == "rode_com_cuidado"


async def test_usuario_com_um_carro_so() -> None:
    carro = _carro()
    historico = HistoricoFalso(carros=[carro])

    await _chamar(_subagente(), historico)

    assert historico.registros[0][0] == carro.id


@pytest.mark.parametrize("quantidade", [0, 2], ids=["nenhum", "dois"])
async def test_sem_saber_o_carro_nao_grava(quantidade: int) -> None:
    historico = HistoricoFalso(carros=[_carro(str(n)) for n in range(quantidade)])

    mensagem = await _chamar(_subagente(), historico)

    assert historico.registros == []
    assert diagnosticar.GUARDADO not in mensagem.text
    assert mensagem.artifact["carro_id"] is None


@pytest.mark.parametrize(
    "erro",
    [OperationalError("INSERT", {}, Exception("fora")), CarroNaoEncontrado("x")],
    ids=["banco-fora", "carro-de-outro"],
)
async def test_falha_ao_gravar_nao_perde_o_diagnostico(erro: Exception) -> None:
    historico = HistoricoFalso(carros=[_carro()], erro=erro)

    mensagem = await _chamar(_subagente(), historico)

    assert mensagem.text.startswith("Diagnóstico pronto.")
    assert mensagem.artifact["carro_id"] is None


async def test_subagente_sem_conclusao() -> None:
    mensagem = await _chamar(_subagente(diagnostico=False), HistoricoFalso())

    assert (
        mensagem.text
        == f"{diagnosticar.SEM_CONCLUSAO} Última fala do especialista: Não deu para concluir."
    )
    assert mensagem.artifact == {"diagnostico": None, "perguntas": []}
