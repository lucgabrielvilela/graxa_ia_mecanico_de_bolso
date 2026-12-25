import asyncio
from typing import Any

import pytest
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from pydantic import SecretStr

from app.core.config import EMBEDDING_DIMENSIONS, ConfigError, Settings
from app.services.embeddings import ServicoEmbeddings, criar_servico_embeddings
from app.services.llm import CotaEsgotada, ErroDeConfiguracaoLLM, LLMIndisponivel
from tests.support.llm_falso import ErroHTTP


class ModeloFalso:
    """Devolve vetores fixos ou levanta os erros do roteiro, em ordem."""

    def __init__(self, *roteiro: BaseException, demora_s: float = 0) -> None:
        self.roteiro = list(roteiro)
        self.demora_s = demora_s
        self.chamadas: list[tuple[str, Any, str | None]] = []

    async def _talvez_falhar(self) -> None:
        await asyncio.sleep(self.demora_s)
        if self.roteiro:
            raise self.roteiro.pop(0)

    async def aembed_documents(
        self, texts: list[str], *, task_type: str | None = None
    ) -> list[list[float]]:
        self.chamadas.append(("documentos", texts, task_type))
        await self._talvez_falhar()
        return [[1.0, 0.0]] * len(texts)

    async def aembed_query(self, text: str, *, task_type: str | None = None) -> list[float]:
        self.chamadas.append(("consulta", text, task_type))
        await self._talvez_falhar()
        return [0.0, 1.0]


async def _nao_dorme(_: float) -> None:
    return None


def _servico(modelo: ModeloFalso, **opcoes: Any) -> ServicoEmbeddings:
    padrao: dict[str, Any] = {"tempo_limite_s": 5, "tentativas": 2, "dormir": _nao_dorme}
    return ServicoEmbeddings(modelo, **(padrao | opcoes))


async def test_documentos_e_consulta_usam_o_tipo_certo() -> None:
    modelo = ModeloFalso()
    servico = _servico(modelo)

    assert await servico.vetores_de_documentos(["a", "b"]) == [[1.0, 0.0], [1.0, 0.0]]
    assert await servico.vetor_de_consulta("freio") == [0.0, 1.0]
    assert modelo.chamadas == [
        ("documentos", ["a", "b"], "RETRIEVAL_DOCUMENT"),
        ("consulta", "freio", "RETRIEVAL_QUERY"),
    ]


async def test_lista_vazia_nao_chama_a_api() -> None:
    modelo = ModeloFalso()

    assert await _servico(modelo).vetores_de_documentos([]) == []
    assert modelo.chamadas == []


async def test_erro_temporario_tenta_de_novo() -> None:
    modelo = ModeloFalso(ErroHTTP(503), ErroHTTP(429, "RESOURCE_EXHAUSTED"))

    assert await _servico(modelo).vetor_de_consulta("freio") == [0.0, 1.0]
    assert len(modelo.chamadas) == 3


async def test_tempo_esgotado_conta_como_temporario() -> None:
    modelo = ModeloFalso(demora_s=1)

    with pytest.raises(LLMIndisponivel):
        await _servico(modelo, tempo_limite_s=0.01, tentativas=1).vetor_de_consulta("freio")
    assert len(modelo.chamadas) == 2


async def test_cota_do_dia_nao_insiste() -> None:
    modelo = ModeloFalso(ErroHTTP(429, "Quota exceeded: EmbedContentRequestsPerDay"))

    with pytest.raises(CotaEsgotada):
        await _servico(modelo).vetor_de_consulta("freio")
    assert len(modelo.chamadas) == 1


async def test_erro_permanente_para_na_hora() -> None:
    modelo = ModeloFalso(ErroHTTP(400, "API key not valid"))

    with pytest.raises(ErroDeConfiguracaoLLM):
        await _servico(modelo).vetores_de_documentos(["a"])
    assert len(modelo.chamadas) == 1


def _settings(**campos: Any) -> Settings:
    return Settings(database_url="postgresql+asyncpg://u:p@localhost/db", **campos)


def test_criar_sem_chave_e_erro_de_configuracao() -> None:
    with pytest.raises(ConfigError, match="GEMINI_API_KEY"):
        criar_servico_embeddings(_settings(gemini_api_key=None))


def test_criar_com_chave_usa_o_modelo_e_o_tamanho_da_coluna() -> None:
    servico = criar_servico_embeddings(
        _settings(gemini_api_key=SecretStr("chave-falsa"), embedding_model="gemini-embedding-2")
    )

    modelo = servico._modelo
    assert isinstance(modelo, GoogleGenerativeAIEmbeddings)
    assert modelo.model == "gemini-embedding-2"
    assert modelo.output_dimensionality == EMBEDDING_DIMENSIONS
