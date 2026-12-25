import uuid

import pytest
from langchain_core.messages import ToolMessage
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError

from app.domain.models import Carro
from app.repositories.carros import CarroSalvo
from app.services.memoria_do_carro import ResultadoSalvarCarro, Situacao
from app.tools.config import ConfigIncompleta, config_da_conversa
from app.tools.salvar_carro import (
    DADOS_INVALIDOS,
    LIMITE_ATINGIDO,
    MEMORIA_INDISPONIVEL,
    NOME,
    criar_ferramenta,
)

USUARIO = uuid.uuid4()
CARRO_ID = uuid.uuid4()


class MemoriaFalsa:
    def __init__(self, resposta: Situacao | Exception = Situacao.NOVO) -> None:
        self.resposta = resposta
        self.chamadas: list[tuple[uuid.UUID, Carro]] = []

    async def salvar_carro(self, usuario_id: uuid.UUID, carro: Carro) -> ResultadoSalvarCarro:
        self.chamadas.append((usuario_id, carro))
        if isinstance(self.resposta, Exception):
            raise self.resposta
        if self.resposta is Situacao.LIMITE:
            return ResultadoSalvarCarro(Situacao.LIMITE, None)
        return ResultadoSalvarCarro(self.resposta, CarroSalvo(CARRO_ID, carro))


def _chamada(**args: object) -> dict[str, object]:
    padrao: dict[str, object] = {"marca": "Fiat", "modelo": "Uno", "ano": 2010}
    return {"name": NOME, "args": padrao | args, "id": "1", "type": "tool_call"}


async def _chamar(memoria: MemoriaFalsa, **args: object) -> ToolMessage:
    ferramenta = criar_ferramenta(memoria)
    mensagem = await ferramenta.ainvoke(_chamada(**args), config=config_da_conversa(USUARIO))
    assert isinstance(mensagem, ToolMessage)
    return mensagem


def test_llm_nao_ve_o_usuario_nos_argumentos() -> None:
    modelo = criar_ferramenta(MemoriaFalsa()).tool_call_schema
    assert isinstance(modelo, type)
    assert issubclass(modelo, BaseModel)
    esquema = modelo.model_json_schema()

    assert set(esquema["properties"]) == {"marca", "modelo", "ano", "km"}
    assert esquema["required"] == ["marca", "modelo", "ano"]


async def test_salva_carro_novo_para_o_usuario_da_conversa() -> None:
    memoria = MemoriaFalsa()

    mensagem = await _chamar(memoria, marca="  Fiat ", km=120_000)

    assert memoria.chamadas == [(USUARIO, Carro(marca="Fiat", modelo="Uno", ano=2010, km=120_000))]
    assert mensagem.content == (
        "Carro salvo: Fiat Uno 2010, 120.000 km. Nas próximas conversas ele já vai estar lembrado."
    )
    assert mensagem.artifact == {
        "id": str(CARRO_ID),
        "situacao": "novo",
        "marca": "Fiat",
        "modelo": "Uno",
        "ano": 2010,
        "km": 120_000,
    }


@pytest.mark.parametrize(
    ("situacao", "inicio"),
    [
        (Situacao.ATUALIZADO, "Quilometragem atualizada: Fiat Uno 2010"),
        (Situacao.IGUAL, "Esse carro já estava salvo: Fiat Uno 2010"),
    ],
)
async def test_carro_que_ja_existia(situacao: Situacao, inicio: str) -> None:
    mensagem = await _chamar(MemoriaFalsa(situacao))

    assert str(mensagem.content).startswith(inicio)
    assert mensagem.artifact["situacao"] == situacao.value


async def test_limite_de_carros() -> None:
    mensagem = await _chamar(MemoriaFalsa(Situacao.LIMITE))

    assert mensagem.content == LIMITE_ATINGIDO
    assert mensagem.artifact == {"situacao": "limite"}


async def test_banco_fora_do_ar_nao_derruba_a_conversa() -> None:
    erro = OperationalError("SELECT 1", {}, Exception("conexão recusada"))

    mensagem = await _chamar(MemoriaFalsa(erro))

    assert mensagem.content == MEMORIA_INDISPONIVEL
    assert mensagem.artifact == {}


@pytest.mark.parametrize(
    "args",
    [{"ano": 1800}, {"ano": 2500}, {"km": -5}, {"marca": "   "}, {"modelo": ""}],
    ids=["ano-antigo", "ano-futuro", "km-negativa", "marca-vazia", "modelo-vazio"],
)
async def test_dados_invalidos_voltam_para_o_llm(args: dict[str, object]) -> None:
    memoria = MemoriaFalsa()

    mensagem = await _chamar(memoria, **args)

    assert mensagem.content == DADOS_INVALIDOS
    assert mensagem.status == "error"
    assert memoria.chamadas == []


async def test_sem_usuario_na_config_e_erro_de_programacao() -> None:
    ferramenta = criar_ferramenta(MemoriaFalsa())

    with pytest.raises(ConfigIncompleta):
        await ferramenta.ainvoke(_chamada(), config={"configurable": {}})
