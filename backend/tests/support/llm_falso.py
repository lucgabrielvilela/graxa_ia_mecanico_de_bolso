"""Modelo de chat falso que devolve falas roteirizadas, sem rede e sem custo.

    modelo = ModeloRoteirizado(roteiro=["Oi!", AIMessage(tool_calls=[...]), ErroHTTP(503)])

Cada chamada consome o próximo item do roteiro: texto e AIMessage viram a
resposta; uma exceção é levantada (para simular o Gemini fora do ar).
"""

from collections.abc import Sequence
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field


class ErroHTTP(Exception):
    """Imita o erro do Gemini, que traz o código HTTP no atributo `code`."""

    def __init__(self, code: int, mensagem: str = "") -> None:
        super().__init__(f"{code} {mensagem}".strip())
        self.code = code


class ModeloRoteirizado(BaseChatModel):
    # Any: o Pydantic tentaria converter as exceções do roteiro em mensagem
    roteiro: list[Any]
    chamadas: list[list[BaseMessage]] = Field(default_factory=list)
    ferramentas: list[Any] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "roteirizado"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.chamadas.append(list(messages))
        if not self.roteiro:
            raise AssertionError("O roteiro do modelo falso acabou: o teste chamou o LLM demais")
        item = self.roteiro.pop(0)
        if isinstance(item, BaseException):
            raise item
        mensagem = item if isinstance(item, AIMessage) else AIMessage(content=item)
        return ChatResult(generations=[ChatGeneration(message=mensagem)])

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ModeloRoteirizado":
        self.ferramentas = list(tools)
        return self
