import logging

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import SecretStr

from app.core.config import ConfigError, Settings
from app.services.llm import (
    CotaEsgotada,
    ErroDeConfiguracaoLLM,
    ErroLLM,
    LLMIndisponivel,
    ServicoLLM,
    TipoErro,
    classificar_erro,
    criar_servico_llm,
)
from tests.support.llm_falso import ErroHTTP, ModeloRoteirizado

MENSAGENS = [HumanMessage(content="Meu carro está fazendo barulho")]
COTA_DO_DIA = "429 RESOURCE_EXHAUSTED quotaId: GenerateRequestsPerDayPerProjectPerModel"


class Relogio:
    """Substitui o asyncio.sleep: registra as esperas sem esperar de verdade."""

    def __init__(self) -> None:
        self.esperas: list[float] = []

    async def __call__(self, segundos: float) -> None:
        self.esperas.append(segundos)


@pytest.fixture
def relogio() -> Relogio:
    return Relogio()


def _servico(*modelos: ModeloRoteirizado, relogio: Relogio, tentativas: int = 2) -> ServicoLLM:
    return ServicoLLM(list(modelos), tentativas=tentativas, dormir=relogio)


# ---------------------------------------------------------------- classificação


@pytest.mark.parametrize(
    ("erro", "tipo"),
    [
        (ErroHTTP(503, "UNAVAILABLE high demand"), TipoErro.TEMPORARIO),
        (ErroHTTP(504, "DEADLINE_EXCEEDED"), TipoErro.TEMPORARIO),
        (ErroHTTP(500), TipoErro.TEMPORARIO),
        (ErroHTTP(429, "quotaId: GenerateRequestsPerMinutePerProject"), TipoErro.TEMPORARIO),
        (ErroHTTP(429, COTA_DO_DIA), TipoErro.COTA_DIARIA),
        (TimeoutError(), TipoErro.TEMPORARIO),
        (ConnectionResetError(), TipoErro.TEMPORARIO),
        (ErroHTTP(400, "INVALID_ARGUMENT"), TipoErro.PERMANENTE),
        (ErroHTTP(403, "PERMISSION_DENIED"), TipoErro.PERMANENTE),
        (ErroHTTP(404, "model not found"), TipoErro.PERMANENTE),
        (ValueError("bug no nosso código"), TipoErro.PERMANENTE),
    ],
)
def test_classifica_erros(erro: Exception, tipo: TipoErro) -> None:
    assert classificar_erro(erro) is tipo


def test_acha_o_codigo_no_erro_original_embrulhado() -> None:
    embrulhado = RuntimeError("Erro da biblioteca do Gemini")
    embrulhado.__cause__ = ErroHTTP(503)

    assert classificar_erro(embrulhado) is TipoErro.TEMPORARIO


def test_timeout_do_httpx_e_temporario() -> None:
    class ReadTimeout(Exception):  # mesmo nome da classe do httpx
        pass

    assert classificar_erro(ReadTimeout()) is TipoErro.TEMPORARIO


# ---------------------------------------------------------------- caminho feliz


async def test_responde_com_o_modelo_principal(relogio: Relogio) -> None:
    principal = ModeloRoteirizado(roteiro=["Pode ser a pastilha de freio."])
    reserva = ModeloRoteirizado(roteiro=[])

    resposta = await _servico(principal, reserva, relogio=relogio).gerar(MENSAGENS)

    assert resposta.content == "Pode ser a pastilha de freio."
    assert principal.chamadas == [MENSAGENS]
    assert reserva.chamadas == []
    assert relogio.esperas == []


# ---------------------------------------------------------------- erros temporários


async def test_erro_temporario_tenta_de_novo_com_espera_crescente(relogio: Relogio) -> None:
    principal = ModeloRoteirizado(roteiro=[ErroHTTP(503), ErroHTTP(503), "Voltou!"])

    resposta = await _servico(principal, relogio=relogio).gerar(MENSAGENS)

    assert resposta.content == "Voltou!"
    assert len(principal.chamadas) == 3
    assert len(relogio.esperas) == 2
    assert relogio.esperas[1] > relogio.esperas[0]


async def test_esgotou_as_tentativas_cai_para_a_reserva(
    relogio: Relogio, caplog: pytest.LogCaptureFixture
) -> None:
    principal = ModeloRoteirizado(roteiro=[ErroHTTP(503)] * 3)
    reserva = ModeloRoteirizado(roteiro=["Resposta do Flash-Lite"])

    resposta = await _servico(principal, reserva, relogio=relogio).gerar(MENSAGENS)

    assert resposta.content == "Resposta do Flash-Lite"
    assert len(principal.chamadas) == 3
    assert "reserva" in caplog.text


async def test_todos_fora_do_ar_levanta_indisponivel(relogio: Relogio) -> None:
    principal = ModeloRoteirizado(roteiro=[ErroHTTP(503)] * 3)
    reserva = ModeloRoteirizado(roteiro=[TimeoutError()] * 3)

    with pytest.raises(LLMIndisponivel):
        await _servico(principal, reserva, relogio=relogio).gerar(MENSAGENS)


# ---------------------------------------------------------------- cota do dia


async def test_cota_do_dia_pula_direto_para_a_reserva(relogio: Relogio) -> None:
    principal = ModeloRoteirizado(roteiro=[ErroHTTP(429, COTA_DO_DIA)])
    reserva = ModeloRoteirizado(roteiro=["Resposta do Flash-Lite"])

    resposta = await _servico(principal, reserva, relogio=relogio).gerar(MENSAGENS)

    assert resposta.content == "Resposta do Flash-Lite"
    assert len(principal.chamadas) == 1, "não adianta insistir com a cota do dia esgotada"
    assert relogio.esperas == []


async def test_cota_do_dia_esgotada_em_todos_levanta_cota_esgotada(relogio: Relogio) -> None:
    principal = ModeloRoteirizado(roteiro=[ErroHTTP(429, COTA_DO_DIA)])
    reserva = ModeloRoteirizado(roteiro=[ErroHTTP(429, COTA_DO_DIA)])

    with pytest.raises(CotaEsgotada):
        await _servico(principal, reserva, relogio=relogio).gerar(MENSAGENS)


async def test_cota_no_principal_e_queda_na_reserva_e_indisponivel(relogio: Relogio) -> None:
    principal = ModeloRoteirizado(roteiro=[ErroHTTP(429, COTA_DO_DIA)])
    reserva = ModeloRoteirizado(roteiro=[ErroHTTP(503)] * 3)

    with pytest.raises(LLMIndisponivel):
        await _servico(principal, reserva, relogio=relogio).gerar(MENSAGENS)


# ---------------------------------------------------------------- erros permanentes


async def test_erro_permanente_para_na_hora(relogio: Relogio) -> None:
    principal = ModeloRoteirizado(roteiro=[ErroHTTP(403, "PERMISSION_DENIED")])
    reserva = ModeloRoteirizado(roteiro=["não deveria chegar aqui"])

    with pytest.raises(ErroDeConfiguracaoLLM):
        await _servico(principal, reserva, relogio=relogio).gerar(MENSAGENS)

    assert reserva.chamadas == []


async def test_logs_de_falha_nao_trazem_a_mensagem_do_usuario(
    relogio: Relogio, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING)
    principal = ModeloRoteirizado(roteiro=[ErroHTTP(503), "ok"])

    await _servico(principal, relogio=relogio).gerar(MENSAGENS)

    assert "barulho" not in caplog.text


# ---------------------------------------------------------------- ferramentas e falso


@tool
def avaliar_risco(sintoma: str) -> str:
    """Avalia o risco do sintoma."""
    return sintoma


async def test_com_ferramentas_liga_as_ferramentas_em_todos_os_modelos(relogio: Relogio) -> None:
    chamada = AIMessage(
        content="", tool_calls=[{"name": "avaliar_risco", "args": {"sintoma": "x"}, "id": "1"}]
    )
    principal = ModeloRoteirizado(roteiro=[chamada])
    reserva = ModeloRoteirizado(roteiro=[])

    servico = _servico(principal, reserva, relogio=relogio).com_ferramentas([avaliar_risco])
    resposta = await servico.gerar(MENSAGENS)

    assert resposta.tool_calls[0]["name"] == "avaliar_risco"
    assert principal.ferramentas == [avaliar_risco]
    assert reserva.ferramentas == [avaliar_risco]


async def test_modelo_falso_avisa_quando_o_roteiro_acaba(relogio: Relogio) -> None:
    with pytest.raises(ErroDeConfiguracaoLLM, match="roteiro"):
        await _servico(ModeloRoteirizado(roteiro=[]), relogio=relogio).gerar(MENSAGENS)


def test_servico_precisa_de_um_modelo() -> None:
    with pytest.raises(ValueError, match="pelo menos um modelo"):
        ServicoLLM([])


# ---------------------------------------------------------------- criação a partir da config


def test_criar_sem_chave_gera_erro_de_configuracao(settings: Settings) -> None:
    with pytest.raises(ConfigError, match="GEMINI_API_KEY"):
        criar_servico_llm(settings)


def test_criar_com_chave_monta_principal_e_reserva(settings: Settings) -> None:
    com_chave = settings.model_copy(
        update={"gemini_api_key": SecretStr("chave-falsa"), "llm_retries": 3}
    )

    servico = criar_servico_llm(com_chave)

    nomes = [m.model for m in servico._modelos]  # type: ignore[attr-defined]
    assert nomes == ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
    assert servico._tentativas == 3
    assert all(m.max_retries == 0 for m in servico._modelos)  # type: ignore[attr-defined]
    principal, reserva = servico._modelos
    assert isinstance(principal, ChatGoogleGenerativeAI)
    assert isinstance(reserva, ChatGoogleGenerativeAI)
    assert principal.thinking_budget == 0
    # O Flash-Lite recusa thinking_budget com 400: a reserva fica no padrão dela
    assert reserva.thinking_budget is None


def test_avaliacao_usa_so_a_reserva_com_freio_de_cota(settings: Settings) -> None:
    com_chave = settings.model_copy(update={"gemini_api_key": SecretStr("chave-falsa")})
    limitador = InMemoryRateLimiter(requests_per_second=1)

    servico = criar_servico_llm(com_chave, so_reserva=True, limitador=limitador)

    assert [m.model for m in servico._modelos] == ["gemini-3.5-flash-lite"]  # type: ignore[attr-defined]
    assert servico._modelos[0].rate_limiter is limitador


async def test_resposta_que_nao_e_do_assistente_e_erro(relogio: Relogio) -> None:

    estranho: RunnableLambda[object, HumanMessage] = RunnableLambda(
        lambda _: HumanMessage(content="isso não veio do modelo")
    )
    servico = ServicoLLM([ModeloRoteirizado(roteiro=[])], dormir=relogio, _executaveis=[estranho])

    with pytest.raises(ErroLLM, match="inesperada"):
        await servico.gerar(MENSAGENS)


async def test_limite_por_minuto_em_todos_tambem_e_cota_esgotada(relogio: Relogio) -> None:
    # Não depende do texto do erro dizer "por dia": 429 até o fim em todos é limite de uso
    principal = ModeloRoteirizado(roteiro=[ErroHTTP(429, "RESOURCE_EXHAUSTED")] * 3)
    reserva = ModeloRoteirizado(roteiro=[ErroHTTP(429, "RESOURCE_EXHAUSTED")] * 3)

    with pytest.raises(CotaEsgotada):
        await _servico(principal, reserva, relogio=relogio).gerar(MENSAGENS)

    assert len(principal.chamadas) == 3, "429 sem 'por dia' ainda merece nova tentativa"


async def test_429_num_modelo_e_queda_no_outro_e_indisponivel(relogio: Relogio) -> None:
    principal = ModeloRoteirizado(roteiro=[ErroHTTP(503)] * 3)
    reserva = ModeloRoteirizado(roteiro=[ErroHTTP(429, "RESOURCE_EXHAUSTED")] * 3)

    with pytest.raises(LLMIndisponivel):
        await _servico(principal, reserva, relogio=relogio).gerar(MENSAGENS)
