"""Chat: roda o agente para uma mensagem e traduz o que acontece em eventos para a tela.

Eventos, na ordem em que podem chegar:
- alerta: a regra fixa achou perigo (sai antes de qualquer chamada ao LLM);
- etapa: o que o agente está fazendo (pensando, diagnosticando, consultando a base...);
- pergunta: o agente parou para perguntar; a próxima mensagem é a resposta;
- resposta: a resposta final, já aprovada pelo verificador;
- erro: algo inesperado quebrou.

O texto da resposta não sai palavra por palavra de propósito: ele só vai para a
tela depois que o verificador aprova. Um rascunho reprovado nunca chega ao usuário.
"""

import logging
import uuid
from collections.abc import AsyncIterator, Sequence
from enum import StrEnum
from typing import Any, cast

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langgraph.types import Command, Interrupt
from pydantic import BaseModel

from app.agents.montagem import Agente
from app.agents.orchestrator.grafo import resposta_do_estado
from app.tools import (
    avaliar_risco,
    buscar_conhecimento,
    buscar_oficinas,
    buscar_preco_peca,
    diagnosticar,
    precos_locais,
    salvar_carro,
)
from app.tools.config import config_da_conversa

logger = logging.getLogger(__name__)

ERRO_INESPERADO = "Deu um erro inesperado do nosso lado. Tenta mandar de novo."


class TipoEvento(StrEnum):
    ALERTA = "alerta"
    ETAPA = "etapa"
    PERGUNTA = "pergunta"
    RESPOSTA = "resposta"
    ERRO = "erro"


class Etapa(StrEnum):
    PENSANDO = "pensando"
    DIAGNOSTICANDO = "diagnosticando"
    CONSULTANDO_BASE = "consultando_base"
    AVALIANDO_RISCO = "avaliando_risco"
    SALVANDO_CARRO = "salvando_carro"
    BUSCANDO_OFICINAS = "buscando_oficinas"
    BUSCANDO_PRECO = "buscando_preco"
    REVISANDO = "revisando"


class Evento(BaseModel):
    tipo: TipoEvento
    dados: dict[str, Any]

    def sse(self) -> str:
        """Formato Server-Sent Events: o navegador lê com EventSource ou fetch."""
        return f"event: {self.tipo.value}\ndata: {self.model_dump_json(include={'dados'})}\n\n"


def _etapa(etapa: Etapa) -> Evento:
    return Evento(tipo=TipoEvento.ETAPA, dados={"etapa": etapa.value})


_ETAPA_DA_FERRAMENTA = {
    buscar_conhecimento.NOME: Etapa.CONSULTANDO_BASE,
    avaliar_risco.NOME: Etapa.AVALIANDO_RISCO,
    salvar_carro.NOME: Etapa.SALVANDO_CARRO,
}


_ETAPA_DO_ORQUESTRADOR = {
    diagnosticar.NOME: Etapa.DIAGNOSTICANDO,
    buscar_oficinas.NOME: Etapa.BUSCANDO_OFICINAS,
    buscar_preco_peca.NOME: Etapa.BUSCANDO_PRECO,
    precos_locais.NOME: Etapa.BUSCANDO_PRECO,
}


def _mensagens(atualizacao: Any) -> list[BaseMessage]:
    if not isinstance(atualizacao, dict):
        return []
    return [m for m in atualizacao.get("messages", []) if isinstance(m, BaseMessage)]


def _do_subagente(no: str, atualizacao: Any) -> list[Evento]:
    if no != "ferramentas":
        return []
    nomes = {m.name for m in _mensagens(atualizacao) if isinstance(m, ToolMessage)}
    return [_etapa(e) for nome, e in _ETAPA_DA_FERRAMENTA.items() if nome in nomes]


def _do_orquestrador(no: str, atualizacao: Any) -> list[Evento]:
    if no == "__interrupt__":
        pausas: Sequence[Interrupt] = atualizacao
        return [Evento(tipo=TipoEvento.PERGUNTA, dados=dict(p.value)) for p in pausas]
    if not isinstance(atualizacao, dict):
        return []
    eventos: list[Evento] = []
    if no == "guarda":
        if atualizacao.get("alerta"):
            eventos.append(Evento(tipo=TipoEvento.ALERTA, dados={"texto": atualizacao["alerta"]}))
        eventos.append(_etapa(Etapa.PENSANDO))
    for mensagem in _mensagens(atualizacao):
        if not isinstance(mensagem, AIMessage):
            continue
        chamadas = {c["name"] for c in mensagem.tool_calls}
        eventos.extend(_etapa(e) for nome, e in _ETAPA_DO_ORQUESTRADOR.items() if nome in chamadas)
    if no == "verificador" and atualizacao.get("correcao"):
        eventos.append(_etapa(Etapa.REVISANDO))
    if atualizacao.get("resposta"):
        eventos.append(Evento(tipo=TipoEvento.RESPOSTA, dados=atualizacao["resposta"]))
    return eventos


def traduzir(namespace: tuple[str, ...], atualizacao: dict[str, Any]) -> list[Evento]:
    """Uma atualização do astream(stream_mode='updates', subgraphs=True) vira eventos."""
    eventos: list[Evento] = []
    for no, dados in atualizacao.items():
        if namespace:
            # A pausa também sobe pelo orquestrador: só conta lá, para não repetir
            if no != "__interrupt__":
                eventos.extend(_do_subagente(no, dados))
        else:
            eventos.extend(_do_orquestrador(no, dados))
    return eventos


async def conversar(
    agente: Agente,
    texto: str,
    usuario_id: uuid.UUID,
    conversa_id: uuid.UUID,
    callbacks: Sequence[BaseCallbackHandler] = (),
) -> AsyncIterator[Evento]:
    """Manda a mensagem (ou a resposta da pergunta pendente) e vai entregando os eventos."""
    config = config_da_conversa(usuario_id, str(conversa_id))
    config["callbacks"] = list(callbacks)
    # O Langfuse agrupa os traces por conversa e por conta (anônima)
    config["metadata"] = {
        "langfuse_session_id": str(conversa_id),
        "langfuse_user_id": str(usuario_id),
    }
    try:
        pendente = (await agente.aget_state(config)).interrupts
        entrada: Any = Command(resume=texto) if pendente else {"messages": [HumanMessage(texto)]}
        if pendente:
            # Na retomada a guarda não roda: avisa já, senão a tela fica parada até o LLM
            yield _etapa(Etapa.DIAGNOSTICANDO)
        terminou = False
        async for item in agente.astream(entrada, config, stream_mode="updates", subgraphs=True):
            namespace, atualizacao = cast(tuple[tuple[str, ...], dict[str, Any]], item)
            for evento in traduzir(namespace, atualizacao):
                terminou |= evento.tipo in {TipoEvento.PERGUNTA, TipoEvento.RESPOSTA}
                yield evento
        if not terminou:
            # Garantia: se o stream não trouxe o fim, lê do estado salvo
            resposta = resposta_do_estado((await agente.aget_state(config)).values)
            if resposta is None:
                raise RuntimeError("o agente terminou sem resposta")
            yield Evento(tipo=TipoEvento.RESPOSTA, dados=resposta.model_dump(mode="json"))
    except Exception:
        logger.exception("Chat: erro ao rodar o agente")
        yield Evento(tipo=TipoEvento.ERRO, dados={"mensagem": ERRO_INESPERADO})


async def transcricao(
    agente: Agente, usuario_id: uuid.UUID, conversa_id: uuid.UUID
) -> dict[str, Any]:
    """A conversa salva, do jeito que a tela mostra: mensagens, perguntas e a pendente."""
    estado = await agente.aget_state(config_da_conversa(usuario_id, str(conversa_id)))
    mensagens: list[dict[str, Any]] = []
    for mensagem in estado.values.get("messages", []):
        if isinstance(mensagem, HumanMessage):
            mensagens.append({"autor": "usuario", "texto": mensagem.text})
        elif isinstance(mensagem, AIMessage) and not mensagem.tool_calls and mensagem.text:
            mensagens.append({"autor": "graxa", "texto": mensagem.text})
        elif isinstance(mensagem, ToolMessage) and isinstance(mensagem.artifact, dict):
            for par in mensagem.artifact.get("perguntas", []):
                mensagens.append({"autor": "graxa", "texto": par["pergunta"]})
                mensagens.append({"autor": "usuario", "texto": par["resposta"]})
    pendente = [dict(p.value) for p in estado.interrupts]
    return {
        "mensagens": mensagens,
        "pergunta_pendente": pendente[0] if pendente else None,
        "ultima_resposta": estado.values.get("resposta"),
    }
