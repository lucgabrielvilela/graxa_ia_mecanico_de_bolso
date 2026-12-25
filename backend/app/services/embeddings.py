"""Embeddings: transforma texto em vetor para a busca no pgvector (RAG).

Os trechos da base usam o tipo RETRIEVAL_DOCUMENT e a pergunta do usuário usa
RETRIEVAL_QUERY: o Gemini ajusta o vetor a cada papel e a busca acerta mais.
Erro temporário ganha nova tentativa, como no serviço de LLM.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from typing import Protocol

from langchain_google_genai import GoogleGenerativeAIEmbeddings

from app.core.config import EMBEDDING_DIMENSIONS, ConfigError, Settings
from app.services.llm import (
    CotaEsgotada,
    Dormir,
    ErroDeConfiguracaoLLM,
    LLMIndisponivel,
    TipoErro,
    classificar_erro,
)

logger = logging.getLogger(__name__)


class ModeloDeEmbeddings(Protocol):
    """O que usamos do GoogleGenerativeAIEmbeddings (e do modelo falso dos testes)."""

    async def aembed_documents(
        self, texts: list[str], *, task_type: str | None = None
    ) -> list[list[float]]: ...

    async def aembed_query(self, text: str, *, task_type: str | None = None) -> list[float]: ...


class GeradorDeVetores(Protocol):
    async def vetores_de_documentos(self, textos: Sequence[str]) -> list[list[float]]: ...

    async def vetor_de_consulta(self, texto: str) -> list[float]: ...


class ServicoEmbeddings:
    def __init__(
        self,
        modelo: ModeloDeEmbeddings,
        *,
        tempo_limite_s: float,
        tentativas: int = 2,
        espera_base_s: float = 0.5,
        dormir: Dormir = asyncio.sleep,
    ) -> None:
        self._modelo = modelo
        self._tempo_limite_s = tempo_limite_s
        self._tentativas = tentativas
        self._espera_base_s = espera_base_s
        self._dormir = dormir

    async def vetores_de_documentos(self, textos: Sequence[str]) -> list[list[float]]:
        if not textos:
            return []
        return await self._com_tentativas(
            lambda: self._modelo.aembed_documents(list(textos), task_type="RETRIEVAL_DOCUMENT")
        )

    async def vetor_de_consulta(self, texto: str) -> list[float]:
        return await self._com_tentativas(
            lambda: self._modelo.aembed_query(texto, task_type="RETRIEVAL_QUERY")
        )

    async def _com_tentativas[T](self, chamar: Callable[[], Awaitable[T]]) -> T:
        for tentativa in range(self._tentativas + 1):
            try:
                async with asyncio.timeout(self._tempo_limite_s):
                    return await chamar()
            except Exception as erro:
                tipo = classificar_erro(erro)
                logger.warning(
                    "Embeddings: falha (%s)",
                    tipo,
                    extra={"tipo_erro": tipo, "tentativa": tentativa, "erro": type(erro).__name__},
                )
                if tipo is TipoErro.PERMANENTE:
                    raise ErroDeConfiguracaoLLM(str(erro)) from erro
                if tipo is TipoErro.COTA_DIARIA:
                    raise CotaEsgotada("Cota de embeddings esgotada") from erro
                if tentativa == self._tentativas:
                    raise LLMIndisponivel("Embeddings fora do ar") from erro
                await self._dormir(self._espera_base_s * 2**tentativa)
        raise AssertionError("inalcançável")  # pragma: no cover


def criar_servico_embeddings(settings: Settings) -> ServicoEmbeddings:
    if settings.gemini_api_key is None:
        raise ConfigError("Configuração inválida: GEMINI_API_KEY não definida")
    modelo = GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model,
        google_api_key=settings.gemini_api_key,
        output_dimensionality=EMBEDDING_DIMENSIONS,
    )
    return ServicoEmbeddings(
        modelo, tempo_limite_s=settings.llm_timeout_s, tentativas=settings.llm_retries
    )
