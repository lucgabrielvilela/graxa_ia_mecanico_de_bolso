"""Ferramenta perguntar_usuario: pausa o agente e mostra uma pergunta com opções (RF02).

O grafo para (interrupt do LangGraph), a tela mostra a pergunta e os botões, e a
conversa continua de onde parou quando chega a resposta:

    await grafo.ainvoke(Command(resume="Sim, vai até o fundo"), config)

Só funciona dentro de um grafo com checkpointer, que guarda onde o agente parou.
"""

from typing import Annotated, Any, Literal

from langchain_core.tools import BaseTool, StructuredTool
from langgraph.types import interrupt
from pydantic import BaseModel, Field, StringConstraints, model_validator

NOME = "perguntar_usuario"
DESCRICAO = (
    "Faz UMA pergunta ao usuário e espera a resposta. Use para as perguntas que o "
    "mecânico faria (quando acontece, desde quando, se tem barulho, cheiro, luz no "
    "painel). Sempre que der, ofereça de 2 a 5 opções curtas e completas, que façam "
    "sentido sozinhas: 'Sim, vai até o fundo' em vez de só 'Sim'."
)
MAX_OPCOES = 5
MAX_RESPOSTA = 500
SEM_RESPOSTA = "(o usuário não respondeu)"

Opcao = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class EntradaPergunta(BaseModel):
    pergunta: str = Field(
        min_length=3, max_length=300, description="A pergunta, curta e em palavras simples"
    )
    opcoes: list[Opcao] = Field(
        default_factory=list,
        max_length=MAX_OPCOES,
        description="De 2 a 5 respostas para clicar; vazio se a pergunta for aberta",
    )

    @model_validator(mode="after")
    def _opcoes_validas(self) -> "EntradaPergunta":
        if len(self.opcoes) == 1:
            raise ValueError("dê pelo menos 2 opções, ou nenhuma")
        if len({o.casefold() for o in self.opcoes}) != len(self.opcoes):
            raise ValueError("as opções não podem se repetir")
        return self


class PerguntaAoUsuario(BaseModel):
    """O que a API manda para a tela quando o agente para para perguntar."""

    tipo: Literal["pergunta"] = "pergunta"
    pergunta: str
    opcoes: list[str]


def ler_resposta(valor: object) -> str:
    """A resposta que chegou no resume: texto limpo e com tamanho limitado."""
    if not isinstance(valor, str) or not valor.strip():
        return SEM_RESPOSTA
    return " ".join(valor.split())[:MAX_RESPOSTA]


def criar_ferramenta() -> BaseTool:
    async def perguntar_usuario(
        pergunta: str, opcoes: list[str] | None = None
    ) -> tuple[str, dict[str, Any]]:
        payload = PerguntaAoUsuario(pergunta=pergunta, opcoes=list(opcoes or []))
        resposta = ler_resposta(interrupt(payload.model_dump()))
        return (
            f"O usuário respondeu: {resposta}",
            {"pergunta": pergunta, "opcoes": payload.opcoes, "resposta": resposta},
        )

    return StructuredTool.from_function(
        coroutine=perguntar_usuario,
        name=NOME,
        description=DESCRICAO,
        args_schema=EntradaPergunta,
        response_format="content_and_artifact",
    )
