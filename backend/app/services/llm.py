"""Serviço de LLM: Gemini com nova tentativa e modelo de reserva.

Ordem de tentativa: o modelo principal (Flash) e, se ele falhar, o de reserva
(Flash-Lite), que tem cota própria no plano grátis. Em cada modelo:

- erro temporário (5xx, tempo esgotado, rede, 429 por minuto): tenta de novo
  com espera crescente;
- cota do dia esgotada (429 diário): pula direto para o próximo modelo;
- erro permanente (chave inválida, modelo inexistente, pedido inválido): para
  na hora, porque insistir não resolve.

Se todos falharem, levanta CotaEsgotada (o mecânico volta amanhã) ou
LLMIndisponivel (tente de novo em instantes). O alerta de perigo não depende
disto: é regra fixa no domínio.
"""

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable, Sequence
from enum import StrEnum
from typing import Any

from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.rate_limiters import BaseRateLimiter
from langchain_core.runnables import Runnable, RunnableConfig
from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import ConfigError, Settings

logger = logging.getLogger(__name__)

ModeloExecutavel = Runnable[LanguageModelInput, BaseMessage]
Dormir = Callable[[float], Awaitable[None]]

ESPERA_MAXIMA_S = 8.0
CODIGO_LIMITE_DE_USO = 429


class ErroLLM(Exception):
    """Falha ao gerar resposta com o LLM."""


class LLMIndisponivel(ErroLLM):
    """Os modelos estão fora do ar ou lentos demais agora. Vale tentar de novo depois."""


class CotaEsgotada(ErroLLM):
    """A cota do dia acabou em todos os modelos. Volta amanhã."""


class ErroDeConfiguracaoLLM(ErroLLM):
    """Chave inválida, modelo inexistente ou pedido malformado: insistir não resolve."""


class TipoErro(StrEnum):
    TEMPORARIO = "temporario"
    COTA_DIARIA = "cota_diaria"
    PERMANENTE = "permanente"


def _cadeia(erro: BaseException) -> list[BaseException]:
    """O erro e as causas dele: a biblioteca do Gemini embrulha o erro original."""
    cadeia: list[BaseException] = []
    atual: BaseException | None = erro
    while atual is not None and len(cadeia) < 5:  # noqa: PLR2004
        cadeia.append(atual)
        atual = atual.__cause__ or atual.__context__
    return cadeia


def _codigo_http(cadeia: list[BaseException]) -> int | None:
    for erro in cadeia:
        for atributo in ("code", "status_code"):
            valor = getattr(erro, atributo, None)
            if isinstance(valor, int):
                return valor
    return None


def _erro_de_rede(cadeia: list[BaseException]) -> bool:
    # Inclui os erros do httpx (ReadTimeout, ConnectError), que não herdam de OSError
    return any(
        isinstance(e, OSError) or "Timeout" in type(e).__name__ or "Connect" in type(e).__name__
        for e in cadeia
    )


def classificar_erro(erro: BaseException) -> TipoErro:
    cadeia = _cadeia(erro)
    codigo = _codigo_http(cadeia)
    if codigo == CODIGO_LIMITE_DE_USO:
        texto = str(erro).lower()
        diario = any(marca in texto for marca in ("perday", "per day", "daily", "per_day"))
        return TipoErro.COTA_DIARIA if diario else TipoErro.TEMPORARIO
    if codigo is not None and 500 <= codigo < 600:  # noqa: PLR2004
        return TipoErro.TEMPORARIO
    if codigo is None and _erro_de_rede(cadeia):
        return TipoErro.TEMPORARIO
    return TipoErro.PERMANENTE


class ServicoLLM:
    """Gera respostas tentando cada modelo em ordem, com nova tentativa nos erros temporários."""

    def __init__(
        self,
        modelos: Sequence[BaseChatModel],
        *,
        tentativas: int = 2,
        espera_base_s: float = 0.5,
        dormir: Dormir = asyncio.sleep,
        _executaveis: Sequence[ModeloExecutavel] | None = None,
    ) -> None:
        if not modelos:
            raise ValueError("ServicoLLM precisa de pelo menos um modelo")
        self._modelos = list(modelos)
        self._executaveis: list[ModeloExecutavel] = list(_executaveis or modelos)
        self._tentativas = tentativas
        self._espera_base_s = espera_base_s
        self._dormir = dormir

    def com_ferramentas(self, ferramentas: Sequence[Any]) -> "ServicoLLM":
        """Mesmo serviço, com as ferramentas do agente ligadas em todos os modelos."""
        return ServicoLLM(
            self._modelos,
            tentativas=self._tentativas,
            espera_base_s=self._espera_base_s,
            dormir=self._dormir,
            _executaveis=[m.bind_tools(ferramentas) for m in self._modelos],
        )

    async def gerar(
        self, mensagens: Sequence[BaseMessage], config: RunnableConfig | None = None
    ) -> AIMessage:
        # Se todos os modelos terminaram em 429, é limite de uso, não queda do servidor.
        # Não depende do texto do erro dizer "por dia": qualquer 429 no fim de tudo conta.
        limite_de_uso_em_todos = True
        for indice, modelo in enumerate(self._executaveis):
            if indice > 0:
                logger.warning("LLM: usando o modelo de reserva", extra={"modelo": indice})
            try:
                return await self._gerar_com_tentativas(modelo, mensagens, config)
            except _FalhaNoModelo as falha:
                limite_de_uso_em_todos &= falha.limite_de_uso
        if limite_de_uso_em_todos:
            raise CotaEsgotada("Limite de uso (429) em todos os modelos")
        raise LLMIndisponivel("Nenhum modelo respondeu")

    async def _gerar_com_tentativas(
        self,
        modelo: ModeloExecutavel,
        mensagens: Sequence[BaseMessage],
        config: RunnableConfig | None,
    ) -> AIMessage:
        for tentativa in range(self._tentativas + 1):
            try:
                resposta = await modelo.ainvoke(list(mensagens), config=config)
            except Exception as erro:
                tipo = classificar_erro(erro)
                logger.warning(
                    "LLM: falha (%s)",
                    tipo,
                    extra={"tipo_erro": tipo, "tentativa": tentativa, "erro": type(erro).__name__},
                )
                if tipo is TipoErro.PERMANENTE:
                    raise ErroDeConfiguracaoLLM(str(erro)) from erro
                if tipo is TipoErro.COTA_DIARIA or tentativa == self._tentativas:
                    limite = _codigo_http(_cadeia(erro)) == CODIGO_LIMITE_DE_USO
                    raise _FalhaNoModelo(limite_de_uso=limite) from erro
                await self._dormir(self._espera(tentativa))
            else:
                if not isinstance(resposta, AIMessage):
                    raise ErroLLM(f"Resposta inesperada do modelo: {type(resposta).__name__}")
                return resposta
        raise AssertionError("inalcançável")  # pragma: no cover

    def _espera(self, tentativa: int) -> float:
        # Espera crescente (0,5 s, 1 s, 2 s...) com um pouco de sorteio, para não
        # bater todo mundo junto no servidor
        base = min(self._espera_base_s * 2**tentativa, ESPERA_MAXIMA_S)
        return base * random.uniform(0.8, 1.2)  # noqa: S311 (não é criptografia)


class _FalhaNoModelo(Exception):
    def __init__(self, *, limite_de_uso: bool) -> None:
        super().__init__("limite de uso" if limite_de_uso else "falha")
        self.limite_de_uso = limite_de_uso


def criar_servico_llm(
    settings: Settings, *, so_reserva: bool = False, limitador: BaseRateLimiter | None = None
) -> ServicoLLM:
    """O serviço do app. As avaliações usam `so_reserva` e `limitador` para caber na cota grátis."""
    if settings.gemini_api_key is None:
        raise ConfigError("Configuração inválida: GEMINI_API_KEY não definida")

    def gemini(modelo: str, **extra: Any) -> ChatGoogleGenerativeAI:
        return ChatGoogleGenerativeAI(
            model=modelo,
            google_api_key=settings.gemini_api_key,
            temperature=settings.llm_temperature,
            max_output_tokens=settings.llm_max_output_tokens,
            timeout=settings.llm_timeout_s,
            rate_limiter=limitador,
            max_retries=0,  # quem tenta de novo é o ServicoLLM, com regra própria
            **extra,
        )

    # O raciocínio só é configurado no principal: o Flash-Lite recusa thinking_budget
    # (400 INVALID_ARGUMENT) e já responde rápido do jeito dele.
    modelos = [gemini(settings.gemini_fallback_model)]
    if not so_reserva:
        principal = gemini(settings.gemini_model, thinking_budget=settings.llm_thinking_budget)
        modelos.insert(0, principal)
    return ServicoLLM(modelos, tentativas=settings.llm_retries)
