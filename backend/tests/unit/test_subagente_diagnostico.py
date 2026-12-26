"""Subagente de diagnóstico com o LLM roteirizado: o grafo, a pausa e as travas."""

import uuid
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agents.subagents.diagnostico import (
    CONCLUIR,
    MAX_PASSOS,
    MAX_PERGUNTAS,
    NAO_EXECUTADA,
    PERGUNTAS_DEMAIS,
    UMA_PERGUNTA_POR_VEZ,
    criar_subagente_diagnostico,
    diagnostico_do_estado,
    relato_do_usuario,
)
from app.domain.models import Carro
from app.domain.risco import NivelRisco
from app.repositories.carros import CarroSalvo
from app.services.llm import ServicoLLM
from app.services.memoria_do_carro import ResultadoSalvarCarro, Situacao
from app.tools import salvar_carro
from app.tools.config import config_da_conversa
from tests.support.llm_falso import ModeloRoteirizado

USUARIO = uuid.uuid4()
CAUSA = {
    "nome": "Pastilha gasta",
    "explicacao": "A pastilha aperta o disco para o carro parar.",
    "confianca": "alta",
    "o_que_o_mecanico_verifica": "A espessura das pastilhas.",
}


def _ia(*chamadas: tuple[str, dict[str, Any]]) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {"name": nome, "args": args, "id": f"c{i}-{uuid.uuid4().hex[:6]}", "type": "tool_call"}
            for i, (nome, args) in enumerate(chamadas)
        ],
    )


def _pergunta(texto: str = "Quando faz o barulho?", opcoes: list[str] | None = None) -> AIMessage:
    return _ia(
        ("perguntar_usuario", {"pergunta": texto, "opcoes": opcoes or ["Ao frear", "Sempre"]})
    )


def _concluir(
    nivel: str = "rode_com_cuidado", causas: list[dict[str, str]] | None = None
) -> AIMessage:
    return _ia((CONCLUIR, {"causas": [CAUSA] if causas is None else causas, "nivel_risco": nivel}))


def _risco(relato: str = "barulho no freio") -> AIMessage:
    return _ia(("avaliar_risco", {"relato": relato}))


class MemoriaFalsa:
    def __init__(self) -> None:
        self.usuarios: list[uuid.UUID] = []

    async def salvar_carro(self, usuario_id: uuid.UUID, carro: Carro) -> ResultadoSalvarCarro:
        self.usuarios.append(usuario_id)
        return ResultadoSalvarCarro(Situacao.NOVO, CarroSalvo(uuid.uuid4(), carro))


class Conversa:
    """Roda o subagente como a API vai rodar: invoca, e a cada pausa responde."""

    def __init__(self, roteiro: list[Any], memoria: MemoriaFalsa | None = None) -> None:
        self.modelo = ModeloRoteirizado(roteiro=roteiro)
        ferramentas = [salvar_carro.criar_ferramenta(memoria or MemoriaFalsa())]
        self.grafo = criar_subagente_diagnostico(
            ServicoLLM([self.modelo], tentativas=0), ferramentas, checkpointer=InMemorySaver()
        )
        self.config = config_da_conversa(USUARIO, str(uuid.uuid4()))

    async def comecar(self, texto: str, **estado: Any) -> dict[str, Any]:
        entrada: Any = {"messages": [HumanMessage(texto)], **estado}
        resultado: dict[str, Any] = await self.grafo.ainvoke(entrada, self.config)
        return resultado

    async def responder(self, resposta: object) -> dict[str, Any]:
        resultado: dict[str, Any] = await self.grafo.ainvoke(Command(resume=resposta), self.config)
        return resultado


def _pausa(estado: dict[str, Any]) -> dict[str, Any]:
    pausas = estado["__interrupt__"]
    assert len(pausas) == 1
    valor: dict[str, Any] = pausas[0].value
    return valor


def _respostas(estado: dict[str, Any]) -> list[ToolMessage]:
    return [m for m in estado["messages"] if isinstance(m, ToolMessage)]


# ---------------------------------------------------------------- fluxo principal


async def test_pergunta_pausa_e_continua_ate_o_diagnostico() -> None:
    conversa = Conversa([_pergunta(), _concluir()])

    pausado = await conversa.comecar("meu carro faz barulho")
    assert _pausa(pausado) == {
        "tipo": "pergunta",
        "pergunta": "Quando faz o barulho?",
        "opcoes": ["Ao frear", "Sempre"],
    }
    assert diagnostico_do_estado(pausado) is None

    final = await conversa.responder("Ao frear")

    diagnostico = diagnostico_do_estado(final)
    assert diagnostico is not None
    assert diagnostico.causas[0].nome == "Pastilha gasta"
    assert diagnostico.nivel_risco is NivelRisco.CUIDADO
    resposta = _respostas(final)[0]
    assert resposta.content == "O usuário respondeu: Ao frear"
    assert resposta.artifact["resposta"] == "Ao frear"
    assert "__interrupt__" not in final


async def test_llm_recebe_o_prompt_e_as_ferramentas() -> None:
    conversa = Conversa([_concluir()])

    await conversa.comecar("barulho ao frear")

    primeira_chamada = conversa.modelo.chamadas[0]
    assert isinstance(primeira_chamada[0], SystemMessage)
    assert "subagente de diagnóstico" in primeira_chamada[0].text
    nomes = {f.name for f in conversa.modelo.ferramentas}
    assert nomes == {"salvar_carro", "perguntar_usuario", "avaliar_risco", CONCLUIR}


async def test_ferramenta_recebe_o_usuario_da_conversa() -> None:
    memoria = MemoriaFalsa()
    salvar = _ia(("salvar_carro", {"marca": "Fiat", "modelo": "Uno", "ano": 2012}))
    conversa = Conversa([salvar, _concluir()], memoria)

    await conversa.comecar("é um uno 2012 com barulho")

    assert memoria.usuarios == [USUARIO]


async def test_resposta_em_texto_termina_sem_diagnostico() -> None:
    conversa = Conversa(["Isso não parece problema no carro. Quer me contar mais?"])

    final = await conversa.comecar("qual o melhor time do Brasil?")

    assert diagnostico_do_estado(final) is None
    assert final["messages"][-1].text.startswith("Isso não parece")


# ---------------------------------------------------------------- risco: a regra fixa manda


async def test_regra_fixa_sobe_o_nivel_do_llm() -> None:
    conversa = Conversa([_concluir("pode_rodar")])

    final = await conversa.comecar("o pedal do freio vai até o fundo")

    diagnostico = diagnostico_do_estado(final)
    assert diagnostico is not None
    assert diagnostico.nivel_risco is NivelRisco.PARE
    assert "Pare o carro" in _respostas(final)[-1].text


async def test_resposta_a_pergunta_tambem_passa_pela_regra() -> None:
    conversa = Conversa([_pergunta("Saiu alguma coisa do capô?"), _concluir("pode_rodar")])

    await conversa.comecar("o carro parou do nada")
    final = await conversa.responder("Sim, saiu fumaça do capô")

    diagnostico = diagnostico_do_estado(final)
    assert diagnostico is not None
    assert diagnostico.nivel_risco is NivelRisco.PARE


async def test_ferramenta_avaliar_risco_no_grafo() -> None:
    conversa = Conversa([_risco("luz do óleo acendeu"), _concluir("pare_o_carro")])

    final = await conversa.comecar("luz do óleo acendeu")

    resposta = _respostas(final)[0]
    assert resposta.name == "avaliar_risco"
    assert resposta.artifact["nivel"] == "pare_o_carro"


# ---------------------------------------------------------------- conclusão


async def test_conclusao_invalida_volta_para_o_llm_corrigir() -> None:
    conversa = Conversa([_concluir(causas=[]), _concluir()])

    final = await conversa.comecar("barulho ao frear")

    erro, ok = _respostas(final)
    assert erro.status == "error"
    assert "Conclusão inválida" in erro.text
    assert "causas" in erro.text
    assert ok.status == "success"
    assert diagnostico_do_estado(final) is not None
    assert len(conversa.modelo.chamadas) == 2


async def test_conclusao_vai_sozinha() -> None:
    junto = _ia(
        ("avaliar_risco", {"relato": "barulho"}),
        (CONCLUIR, {"causas": [CAUSA], "nivel_risco": "pode_rodar"}),
        (CONCLUIR, {"causas": [CAUSA], "nivel_risco": "pare_o_carro"}),
    )
    conversa = Conversa([junto])

    final = await conversa.comecar("barulho ao frear")

    risco, conclusao, repetida = _respostas(final)
    assert risco.text == repetida.text == NAO_EXECUTADA
    assert conclusao.status == "success"
    diagnostico = diagnostico_do_estado(final)
    assert diagnostico is not None
    # Vale a primeira conclusão; a regra fixa ainda sobe por causa do freio
    assert diagnostico.nivel_risco is NivelRisco.CUIDADO


# ---------------------------------------------------------------- travas (RF02, RNF10)


async def test_uma_pergunta_por_vez() -> None:
    duas = _ia(
        ("perguntar_usuario", {"pergunta": "Quando faz o barulho?", "opcoes": []}),
        ("perguntar_usuario", {"pergunta": "Desde quando?", "opcoes": []}),
    )
    conversa = Conversa([duas, _concluir()])

    pausado = await conversa.comecar("barulho")
    assert _pausa(pausado)["pergunta"] == "Quando faz o barulho?"
    final = await conversa.responder("Ao frear")

    primeira, segunda = _respostas(final)[:2]
    assert primeira.text == "O usuário respondeu: Ao frear"
    assert segunda.text == UMA_PERGUNTA_POR_VEZ


async def test_limite_de_perguntas() -> None:
    conversa = Conversa([_pergunta(), _concluir()])

    final = await conversa.comecar("barulho", perguntas=MAX_PERGUNTAS)

    assert "__interrupt__" not in final
    assert _respostas(final)[0].text == PERGUNTAS_DEMAIS


async def test_limite_de_passos_por_mensagem() -> None:
    conversa = Conversa([_risco() for _ in range(MAX_PASSOS)])

    final = await conversa.comecar("barulho")

    assert final["limite_atingido"] is True
    assert diagnostico_do_estado(final) is None
    assert len(conversa.modelo.chamadas) == MAX_PASSOS


async def test_resposta_do_usuario_zera_os_passos() -> None:
    antes = [_risco() for _ in range(MAX_PASSOS - 1)]
    depois = [_risco() for _ in range(MAX_PASSOS - 1)]
    conversa = Conversa([*antes, _pergunta(), *depois, _concluir()])

    await conversa.comecar("barulho")
    final = await conversa.responder("Ao frear")

    assert not final.get("limite_atingido")
    assert diagnostico_do_estado(final) is not None


@pytest.mark.parametrize("resposta", ["", "   ", 42], ids=["vazia", "espacos", "numero"])
async def test_resposta_vazia_ou_estranha(resposta: object) -> None:
    conversa = Conversa([_pergunta(), _concluir()])

    await conversa.comecar("barulho")
    final = await conversa.responder(resposta)

    assert _respostas(final)[0].text == "O usuário respondeu: (o usuário não respondeu)"


# ---------------------------------------------------------------- utilitários


def test_relato_junta_mensagens_e_respostas_sem_as_perguntas() -> None:
    mensagens = [
        HumanMessage("barulho ao frear"),
        AIMessage("..."),
        ToolMessage(
            "O usuário respondeu: sim",
            tool_call_id="1",
            name="perguntar_usuario",
            artifact={"pergunta": "Sai fumaça?", "resposta": "não"},
        ),
        ToolMessage("Nível: pode rodar", tool_call_id="2", name="avaliar_risco", artifact={}),
        ToolMessage("sem artefato", tool_call_id="3", name="perguntar_usuario"),
    ]

    assert relato_do_usuario(mensagens) == "barulho ao frear\nnão"
