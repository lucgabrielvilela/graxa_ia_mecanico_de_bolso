import pytest
from pydantic import ValidationError

from app.domain.models import Carro, CausaProvavel, Confianca, Diagnostico
from app.domain.risco import NivelRisco


def _causa(nome: str = "Pastilha de freio gasta") -> CausaProvavel:
    return CausaProvavel(
        nome=nome,
        explicacao="A pastilha é a peça que aperta o disco para o carro parar.",
        confianca=Confianca.ALTA,
        o_que_o_mecanico_verifica="A espessura das pastilhas e o estado do disco.",
    )


# ---------------------------------------------------------------- Carro (RF01)


def test_carro_valido() -> None:
    carro = Carro(marca="  Fiat ", modelo="Uno", ano=2010, km=120_000)

    assert carro.marca == "Fiat"
    assert carro.descricao == "Fiat Uno 2010"


def test_km_e_opcional() -> None:
    assert Carro(marca="VW", modelo="Gol", ano=2015).km is None


def test_mesmo_carro_ignora_maiuscula_acento_espaco_e_km() -> None:
    carro = Carro(marca="Citroën", modelo="C3  Picasso", ano=2012, km=90_000)

    assert carro.mesmo_carro(Carro(marca="citroen", modelo="c3 picasso", ano=2012))


@pytest.mark.parametrize(
    "outro",
    [
        Carro(marca="Fiat", modelo="Uno", ano=2011),
        Carro(marca="Fiat", modelo="Palio", ano=2010),
        Carro(marca="VW", modelo="Uno", ano=2010),
    ],
    ids=["outro-ano", "outro-modelo", "outra-marca"],
)
def test_carros_diferentes(outro: Carro) -> None:
    assert not Carro(marca="Fiat", modelo="Uno", ano=2010).mesmo_carro(outro)


@pytest.mark.parametrize(
    "campos",
    [
        {"ano": 1900},
        {"ano": 2200},
        {"km": -1},
        {"marca": "   "},
        {"modelo": "x" * 61},
    ],
    ids=["ano-antigo", "ano-futuro", "km-negativo", "marca-vazia", "modelo-longo"],
)
def test_carro_invalido(campos: dict[str, object]) -> None:
    dados: dict[str, object] = {"marca": "Fiat", "modelo": "Uno", "ano": 2010} | campos

    with pytest.raises(ValidationError):
        Carro.model_validate(dados)


# ---------------------------------------------------------------- Diagnóstico (RF03, RF04)


def test_diagnostico_com_uma_a_tres_causas() -> None:
    diagnostico = Diagnostico(
        causas=[_causa(), _causa("Disco de freio empenado")],
        nivel_risco=NivelRisco.CUIDADO,
    )

    assert len(diagnostico.causas) == 2
    assert diagnostico.recomenda_mecanico is True


@pytest.mark.parametrize("quantidade", [0, 4])
def test_diagnostico_fora_de_1_a_3_causas_e_invalido(quantidade: int) -> None:
    with pytest.raises(ValidationError):
        Diagnostico(causas=[_causa()] * quantidade, nivel_risco=NivelRisco.CUIDADO)


def test_diagnostico_sempre_recomenda_mecanico() -> None:
    # RF04 e RNF01: não existe diagnóstico que dispense o mecânico
    with pytest.raises(ValidationError):
        Diagnostico.model_validate(
            {"causas": [_causa()], "nivel_risco": "pode_rodar", "recomenda_mecanico": False}
        )


def test_causa_exige_explicacao_e_o_que_o_mecanico_verifica() -> None:
    with pytest.raises(ValidationError):
        CausaProvavel.model_validate({"nome": "Bateria", "explicacao": "", "confianca": "media"})


def test_modelos_sao_imutaveis() -> None:
    carro = Carro(marca="Fiat", modelo="Uno", ano=2010)

    with pytest.raises(ValidationError):
        carro.ano = 2020  # type: ignore[misc]
