"""Textos fixos do orquestrador: alerta, resposta segura e erro sempre passam no verificador."""

import pytest

from app.agents.checkpointer import (
    TABELAS_DO_CHECKPOINTER,
    incluir_no_alembic,
    url_do_psycopg,
)
from app.agents.orchestrator.respostas import (
    COTA_DO_DIA,
    FORA_DO_AR,
    SEM_RESPOSTA_SEGURA,
    Origem,
    alerta,
    resposta_de_erro,
    resposta_segura,
)
from app.domain.models import CausaProvavel, Confianca, Diagnostico
from app.domain.risco import NivelRisco, detectar_sinais
from app.domain.verificador import RespostaAgente, TipoResposta, verificar_resposta
from app.services.llm import CotaEsgotada, LLMIndisponivel

DIAGNOSTICO = Diagnostico(
    causas=[
        CausaProvavel(
            nome="Pastilha gasta",
            explicacao="A pastilha aperta o disco.",
            confianca=Confianca.ALTA,
            o_que_o_mecanico_verifica="A espessura das pastilhas.",
        )
    ],
    nivel_risco=NivelRisco.CUIDADO,
)


def test_alerta_so_para_perigo() -> None:
    assert alerta(tuple(detectar_sinais("barulho no freio"))) is None
    texto = alerta(tuple(detectar_sinais("saiu fumaça e a luz do óleo acendeu")))
    assert texto is not None
    assert "Fumaça ou fogo" in texto
    assert "Luz do óleo acesa" in texto
    assert "guincho" in texto


@pytest.mark.parametrize("diagnostico", [DIAGNOSTICO, None], ids=["com", "sem"])
@pytest.mark.parametrize("nivel_minimo", list(NivelRisco))
def test_resposta_segura_passa_no_verificador(
    diagnostico: Diagnostico | None, nivel_minimo: NivelRisco
) -> None:
    resposta = resposta_segura(diagnostico, nivel_minimo, None)

    assert resposta.origem is Origem.SEGURA
    assert resposta.nivel_risco is not None
    assert resposta.nivel_risco >= nivel_minimo
    resultado = verificar_resposta(
        RespostaAgente(texto=resposta.texto, nivel_risco=resposta.nivel_risco), nivel_minimo
    )
    assert resultado.aprovada, resultado.problemas


def test_resposta_segura_sobe_para_o_nivel_do_diagnostico() -> None:
    resposta = resposta_segura(DIAGNOSTICO, NivelRisco.PODE_RODAR, None)

    assert resposta.nivel_risco is NivelRisco.CUIDADO
    assert "- Pastilha gasta" in resposta.texto


def test_resposta_segura_sem_diagnostico() -> None:
    assert resposta_segura(None, NivelRisco.PODE_RODAR, None).texto.startswith(SEM_RESPOSTA_SEGURA)


@pytest.mark.parametrize(
    ("erro", "inicio"),
    [(CotaEsgotada("x"), COTA_DO_DIA), (LLMIndisponivel("x"), FORA_DO_AR)],
)
def test_resposta_de_erro(erro: Exception, inicio: str) -> None:
    sem_alerta = resposta_de_erro(erro, NivelRisco.PARE, None)  # type: ignore[arg-type]
    com_alerta = resposta_de_erro(erro, NivelRisco.PARE, "Pare o carro.")  # type: ignore[arg-type]

    assert sem_alerta.texto.startswith(inicio)
    assert "mecânico" in sem_alerta.texto
    assert sem_alerta.tipo is TipoResposta.RESPOSTA
    assert sem_alerta.nivel_risco is None
    assert com_alerta.nivel_risco is NivelRisco.PARE
    assert com_alerta.alerta == "Pare o carro."


# ---------------------------------------------------------------- checkpointer


@pytest.mark.parametrize(
    ("url", "esperada"),
    [
        ("postgresql+asyncpg://u:s@host:5432/db", "postgresql://u:s@host:5432/db"),
        ("postgresql://u:s@host/db?sslmode=require", "postgresql://u:s@host/db?sslmode=require"),
    ],
)
def test_url_do_psycopg(url: str, esperada: str) -> None:
    assert url_do_psycopg(url) == esperada


def test_url_sem_esquema_e_erro() -> None:
    with pytest.raises(ValueError, match="esquema"):
        url_do_psycopg("host/db")


def test_alembic_ignora_so_as_tabelas_do_checkpointer() -> None:
    assert all(not incluir_no_alembic(nome, "table", None) for nome in TABELAS_DO_CHECKPOINTER)
    assert incluir_no_alembic("cars", "table", None)
    assert incluir_no_alembic("checkpoints", "column", None)
