"""Ferramenta diagnosticar: o orquestrador chama o subagente de diagnóstico (padrão supervisor).

O subagente roda dentro desta ferramenta, com a mesma config da conversa: as
pausas de perguntar_usuario sobem até a API e a conversa continua de onde parou.
Quando o diagnóstico fecha, ele vai para o histórico do carro (RF05).
"""

import logging
import uuid
from typing import Any, Protocol

from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.runnables import Runnable, RunnableConfig
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from app.agents.subagents.diagnostico import carro_do_estado, diagnostico_do_estado
from app.domain.models import Diagnostico
from app.repositories.carros import CarroNaoEncontrado, CarroSalvo
from app.tools import perguntar_usuario as ferramenta_pergunta
from app.tools.config import CHAVE_CONVERSA, usuario_da_config

logger = logging.getLogger(__name__)

NOME = "diagnosticar"
DESCRICAO = (
    "Chama o especialista em diagnóstico do Graxa.ia. Use sempre que o usuário contar "
    "um problema, barulho, luz no painel ou comportamento estranho do carro. Ele faz "
    "as perguntas que precisar e devolve as causas prováveis e o nível de risco. "
    "Passe o relato com as palavras do usuário e tudo o que ele já contou."
)
SEM_CONCLUSAO = "O diagnóstico não fechou."
GUARDADO = "O carro e este diagnóstico já estão salvos no histórico do usuário."


class EntradaDiagnostico(BaseModel):
    relato: str = Field(
        min_length=3,
        max_length=2000,
        description="O problema do carro com as palavras do usuário, juntando o que ele contou",
    )


class Historico(Protocol):
    async def carros(self, usuario_id: uuid.UUID) -> list[CarroSalvo]: ...

    async def registrar_diagnostico(
        self,
        usuario_id: uuid.UUID,
        carro_id: uuid.UUID,
        sintoma: str,
        diagnostico: Diagnostico,
        conversa_id: str | None = None,
    ) -> uuid.UUID: ...


def formatar(diagnostico: Diagnostico) -> str:
    linhas = [f"Diagnóstico pronto. Nível de risco: {diagnostico.nivel_risco.rotulo}."]
    for numero, causa in enumerate(diagnostico.causas, start=1):
        linhas.append(
            f"{numero}. {causa.nome} (confiança {causa.confianca.value}): {causa.explicacao} "
            f"O mecânico vai verificar: {causa.o_que_o_mecanico_verifica}"
        )
    return "\n".join(linhas)


def perguntas_feitas(estado: dict[str, Any]) -> list[dict[str, str]]:
    """As perguntas do especialista e as respostas do usuário, para a tela mostrar depois."""
    pares = []
    for mensagem in estado.get("messages", []):
        artefato = getattr(mensagem, "artifact", None)
        if (
            isinstance(mensagem, ToolMessage)
            and mensagem.name == ferramenta_pergunta.NOME
            and isinstance(artefato, dict)
        ):
            pares.append({"pergunta": artefato["pergunta"], "resposta": artefato["resposta"]})
    return pares


async def _registrar(
    historico: Historico,
    estado: dict[str, Any],
    diagnostico: Diagnostico,
    relato: str,
    config: RunnableConfig,
) -> uuid.UUID | None:
    """Grava no histórico do carro. Se não souber qual é o carro, ou o banco falhar, segue."""
    usuario_id = usuario_da_config(config)
    try:
        carro_id = carro_do_estado(estado)
        if carro_id is None:
            carros = await historico.carros(usuario_id)
            if len(carros) != 1:
                return None
            carro_id = carros[0].id
        conversa = config.get("configurable", {}).get(CHAVE_CONVERSA)
        await historico.registrar_diagnostico(usuario_id, carro_id, relato, diagnostico, conversa)
    except (SQLAlchemyError, CarroNaoEncontrado) as erro:
        logger.warning("Histórico: diagnóstico não gravado", extra={"erro": type(erro).__name__})
        return None
    return carro_id


def criar_ferramenta(subagente: Runnable[Any, Any], historico: Historico) -> BaseTool:
    async def diagnosticar(relato: str, config: RunnableConfig) -> tuple[str, dict[str, Any]]:
        estado: dict[str, Any] = await subagente.ainvoke(
            {"messages": [HumanMessage(relato)]}, config
        )
        diagnostico = diagnostico_do_estado(estado)
        if diagnostico is None:
            ultima = estado["messages"][-1].text if estado.get("messages") else ""
            artefato_vazio = {"diagnostico": None, "perguntas": perguntas_feitas(estado)}
            return f"{SEM_CONCLUSAO} Última fala do especialista: {ultima}", artefato_vazio
        carro_id = await _registrar(historico, estado, diagnostico, relato, config)
        texto = formatar(diagnostico)
        if carro_id is not None:
            texto += f"\n{GUARDADO}"
        artefato = {
            "diagnostico": diagnostico.model_dump(mode="json"),
            "carro_id": None if carro_id is None else str(carro_id),
            "perguntas": perguntas_feitas(estado),
        }
        return texto, artefato

    return StructuredTool.from_function(
        coroutine=diagnosticar,
        name=NOME,
        description=DESCRICAO,
        args_schema=EntradaDiagnostico,
        response_format="content_and_artifact",
    )
