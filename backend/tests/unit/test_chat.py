"""Tradução do stream do agente em eventos e as garantias do chat quando algo foge do roteiro."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command, Interrupt
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.agents.montagem import montar_agente
from app.agents.orchestrator.respostas import resposta_segura
from app.core.config import Settings
from app.domain.risco import NivelRisco
from app.main import create_app
from app.services.chat import ERRO_INESPERADO, Evento, TipoEvento, conversar, traduzir

SUB = ("ferramentas:abc",)


def _tipos(eventos: list[Evento]) -> list[str]:
    return [e.tipo.value for e in eventos]


def test_evento_no_formato_sse() -> None:
    evento = Evento(tipo=TipoEvento.ETAPA, dados={"etapa": "pensando"})

    assert evento.sse() == 'event: etapa\ndata: {"dados":{"etapa":"pensando"}}\n\n'


def test_subagente_so_anuncia_ferramentas_conhecidas() -> None:
    mensagens = [
        ToolMessage("x", tool_call_id="1", name="buscar_conhecimento"),
        ToolMessage("x", tool_call_id="2", name="avaliar_risco"),
        ToolMessage("x", tool_call_id="3", name="perguntar_usuario"),
    ]

    eventos = traduzir(SUB, {"ferramentas": {"messages": mensagens}})

    assert [e.dados["etapa"] for e in eventos] == ["consultando_base", "avaliando_risco"]


def test_subagente_ignora_outros_nos_atualizacao_vazia_e_a_pausa() -> None:
    pausa = (Interrupt(value={"tipo": "pergunta"}),)

    assert traduzir(SUB, {"modelo": {"messages": [AIMessage("oi")]}}) == []
    assert traduzir(SUB, {"ferramentas": None}) == []
    # A pausa sobe pelo orquestrador também: só conta uma vez
    assert traduzir(SUB, {"__interrupt__": pausa}) == []


def test_orquestrador_pausa_vira_pergunta() -> None:
    dados = {"tipo": "pergunta", "pergunta": "Onde?", "opcoes": []}

    [evento] = traduzir((), {"__interrupt__": (Interrupt(value=dados),)})

    assert evento.tipo is TipoEvento.PERGUNTA
    assert evento.dados == dados


def test_orquestrador_guarda_sem_alerta_so_pensa() -> None:
    eventos = traduzir((), {"guarda": {"alerta": None, "nivel_minimo": None}})

    assert [e.dados for e in eventos] == [{"etapa": "pensando"}]


def test_orquestrador_anuncia_diagnostico_e_buscas() -> None:
    chamadas = [
        {"name": "diagnosticar", "args": {}, "id": "1"},
        {"name": "buscar_oficinas", "args": {"lugar": "Recife"}, "id": "2"},
        {"name": "buscar_preco_peca", "args": {"peca": "pastilha"}, "id": "4"},
        {"name": "outra", "args": {}, "id": "3"},
    ]
    atualizacao = {
        "messages": [ToolMessage("x", tool_call_id="0"), AIMessage("", tool_calls=chamadas)]
    }

    eventos = traduzir((), {"orquestrador": atualizacao})

    assert [e.dados["etapa"] for e in eventos] == [
        "diagnosticando",
        "buscando_oficinas",
        "buscando_preco",
    ]


def test_verificador_reprovando_anuncia_revisao() -> None:
    eventos = traduzir((), {"verificador": {"correcao": "faltou o nível de risco"}})

    assert [e.dados for e in eventos] == [{"etapa": "revisando"}]


def test_verificador_aprovando_nao_anuncia_nada() -> None:
    assert traduzir((), {"verificador": {"correcao": None}}) == []


def test_no_sem_atualizacao_e_ignorado() -> None:
    assert traduzir((), {"orquestrador": None}) == []


@dataclass
class Estado:
    values: dict[str, Any] = field(default_factory=dict)
    interrupts: tuple[Interrupt, ...] = ()


@dataclass
class AgenteFalso:
    """Imita só o que o chat usa do grafo compilado."""

    atualizacoes: list[tuple[tuple[str, ...], dict[str, Any]]] = field(default_factory=list)
    estado: Estado = field(default_factory=Estado)
    quebra: Exception | None = None
    entradas: list[Any] = field(default_factory=list)
    configs: list[Any] = field(default_factory=list)

    async def aget_state(self, config: Any) -> Estado:
        return self.estado

    async def astream(self, entrada: Any, config: Any, **_: Any) -> AsyncIterator[Any]:
        self.entradas.append(entrada)
        self.configs.append(config)
        if self.quebra is not None:
            raise self.quebra
        for item in self.atualizacoes:
            yield item


async def _rodar(agente: AgenteFalso, texto: str = "oi") -> list[Evento]:
    return [e async for e in conversar(agente, texto, uuid.uuid4(), uuid.uuid4())]  # type: ignore[arg-type]


async def test_mensagem_nova_vai_como_mensagem_e_leva_os_metadados_do_langfuse() -> None:
    resposta = resposta_segura(None, NivelRisco.CUIDADO, None).model_dump(mode="json")
    agente = AgenteFalso(atualizacoes=[((), {"orquestrador": {"resposta": resposta}})])
    usuario, conversa = uuid.uuid4(), uuid.uuid4()

    eventos = [e async for e in conversar(agente, "oi", usuario, conversa)]  # type: ignore[arg-type]

    assert _tipos(eventos) == ["resposta"]
    assert agente.entradas[0]["messages"][0].content == "oi"
    assert agente.configs[0]["metadata"] == {
        "langfuse_session_id": str(conversa),
        "langfuse_user_id": str(usuario),
    }


async def test_com_pergunta_pendente_o_texto_vira_a_resposta() -> None:
    agente = AgenteFalso(
        atualizacoes=[((), {"__interrupt__": (Interrupt(value={"tipo": "pergunta"}),)})],
        estado=Estado(interrupts=(Interrupt(value={"tipo": "pergunta"}),)),
    )

    eventos = await _rodar(agente, "Faz tempo")

    # A etapa sai antes de qualquer chamada ao LLM
    assert _tipos(eventos) == ["etapa", "pergunta"]
    assert eventos[0].dados == {"etapa": "diagnosticando"}
    [entrada] = agente.entradas
    assert isinstance(entrada, Command)
    assert entrada.resume == "Faz tempo"


async def test_sem_fim_no_stream_le_a_resposta_do_estado() -> None:
    resposta = resposta_segura(None, NivelRisco.PARE, None).model_dump(mode="json")
    agente = AgenteFalso(estado=Estado(values={"resposta": resposta}))

    eventos = await _rodar(agente)

    assert _tipos(eventos) == ["resposta"]
    assert eventos[0].dados["nivel_risco"] == "pare_o_carro"


async def test_sem_resposta_nenhuma_vira_erro() -> None:
    eventos = await _rodar(AgenteFalso())

    assert [(e.tipo, e.dados) for e in eventos] == [
        (TipoEvento.ERRO, {"mensagem": ERRO_INESPERADO})
    ]


async def test_agente_quebrando_vira_erro_e_nao_derruba_o_stream() -> None:
    eventos = await _rodar(AgenteFalso(quebra=RuntimeError("banco caiu")))

    assert _tipos(eventos) == ["erro"]


def test_montar_agente_liga_as_pecas(settings: Settings) -> None:
    com_chave = settings.model_copy(update={"gemini_api_key": SecretStr("chave-de-teste")})
    sessoes = async_sessionmaker(create_async_engine(str(com_chave.database_url)))

    agente = montar_agente(com_chave, sessoes, InMemorySaver())

    assert {"guarda", "orquestrador", "ferramentas", "verificador"} <= set(agente.nodes)


async def test_agente_pronto_nao_e_trocado_ao_subir(settings: Settings) -> None:
    agente = AgenteFalso()
    app = create_app(settings.model_copy(update={"gemini_api_key": SecretStr("x")}), agente=agente)  # type: ignore[arg-type]

    async with app.router.lifespan_context(app):
        assert app.state.agente is agente
        assert app.state.checkpointer is None
