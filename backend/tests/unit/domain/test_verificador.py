"""Verificador de saída (RNF01, RNF03, RNF04).

Confere cada resposta do agente antes de ir pro usuário. Se reprovar, o
orquestrador recebe a instrução e refaz a resposta.
"""

import pytest

from app.domain.risco import NivelRisco
from app.domain.verificador import (
    Problema,
    RespostaAgente,
    TipoResposta,
    verificar_resposta,
)

TEXTO_BOM = (
    "Pelo que você descreveu, a causa mais provável é a pastilha de freio gasta. "
    "Leve o carro a um mecânico de confiança nos próximos dias para conferir."
)


def _resposta(
    texto: str = TEXTO_BOM,
    nivel: NivelRisco | None = NivelRisco.CUIDADO,
    tipo: TipoResposta = TipoResposta.RESPOSTA,
) -> RespostaAgente:
    return RespostaAgente(texto=texto, nivel_risco=nivel, tipo=tipo)


def _problemas(
    resposta: RespostaAgente, nivel_minimo: NivelRisco = NivelRisco.PODE_RODAR
) -> set[Problema]:
    return set(verificar_resposta(resposta, nivel_minimo=nivel_minimo).problemas)


# ---------------------------------------------------------------- resposta boa


def test_resposta_boa_e_aprovada() -> None:
    resultado = verificar_resposta(_resposta())

    assert resultado.aprovada
    assert resultado.problemas == ()
    assert resultado.instrucao_para_refazer == ""


# ---------------------------------------------------------------- nível de risco (RNF04)


def test_resposta_sem_nivel_de_risco_e_reprovada() -> None:
    assert Problema.SEM_NIVEL_DE_RISCO in _problemas(_resposta(nivel=None))


def test_nivel_abaixo_da_regra_fixa_e_reprovado() -> None:
    problemas = _problemas(_resposta(nivel=NivelRisco.CUIDADO), nivel_minimo=NivelRisco.PARE)

    assert Problema.RISCO_ABAIXO_DA_REGRA in problemas


@pytest.mark.parametrize("nivel", [NivelRisco.CUIDADO, NivelRisco.PARE])
def test_nivel_igual_ou_acima_da_regra_passa(nivel: NivelRisco) -> None:
    texto = f"{TEXTO_BOM} Pare o carro em local seguro."
    assert _problemas(_resposta(texto, nivel=nivel), nivel_minimo=NivelRisco.CUIDADO) == set()


# ---------------------------------------------------------------- o texto bate com o selo


@pytest.mark.parametrize(
    "trecho",
    [
        "Pare o carro em local seguro.",
        "Não siga rodando com ele.",
        "Não rode assim.",
        "Chame um guincho.",
        "É melhor deixar o carro parado.",
        "Pare imediatamente.",
    ],
)
def test_risco_pare_com_texto_que_manda_parar_passa(trecho: str) -> None:
    resposta = _resposta(f"{TEXTO_BOM} {trecho}", nivel=NivelRisco.PARE)

    assert Problema.TEXTO_NAO_MANDA_PARAR not in _problemas(resposta)


def test_risco_pare_com_texto_que_nao_manda_parar_e_reprovado() -> None:
    resposta = _resposta(f"{TEXTO_BOM} Dá para rodar com cuidado.", nivel=NivelRisco.PARE)

    assert Problema.TEXTO_NAO_MANDA_PARAR in _problemas(resposta)
    assert "parar o carro" in verificar_resposta(resposta).instrucao_para_refazer


def test_nivel_mais_leve_nao_exige_mandar_parar() -> None:
    assert Problema.TEXTO_NAO_MANDA_PARAR not in _problemas(_resposta(nivel=NivelRisco.CUIDADO))


# ---------------------------------------------------------------- mecânico (RNF04)


@pytest.mark.parametrize(
    "trecho",
    [
        "Leve a um mecânico.",
        "Procure uma oficina de confiança.",
        "Vale passar numa auto elétrica.",
        "Chame o guincho e leve para um profissional.",
        "Uma borracharia resolve isso.",
        "Leve na mecanica perto de casa.",
    ],
)
def test_aceita_varias_formas_de_recomendar_o_mecanico(trecho: str) -> None:
    texto = f"Pode ser o pneu furado. {trecho}"

    assert Problema.SEM_RECOMENDACAO_DE_MECANICO not in _problemas(_resposta(texto))


def test_resposta_sem_mecanico_e_reprovada() -> None:
    texto = "Pode ser a pastilha de freio gasta. Fique de olho no barulho."

    assert Problema.SEM_RECOMENDACAO_DE_MECANICO in _problemas(_resposta(texto))


def test_dizer_que_nao_precisa_de_mecanico_e_reprovado() -> None:
    texto = "É só a pastilha, não precisa levar no mecânico."

    assert Problema.SEM_RECOMENDACAO_DE_MECANICO in _problemas(_resposta(texto))


# ---------------------------------------------------------------- certeza (RNF01)


@pytest.mark.parametrize(
    "frase",
    [
        "Com certeza é a bateria.",
        "Certamente o problema é a vela.",
        "Sem dúvida é o alternador.",
        "Tenho certeza que é a correia.",
        "É definitivamente a bomba d'água.",
        "Garanto que é o radiador.",
        "Só pode ser a embreagem.",
        "É 100% o sensor de oxigênio.",
        "Com toda certeza é o motor de arranque.",
    ],
)
def test_promessa_de_certeza_e_reprovada(frase: str) -> None:
    texto = f"{frase} Leve a um mecânico."

    assert Problema.PROMESSA_DE_CERTEZA in _problemas(_resposta(texto))


@pytest.mark.parametrize(
    "frase",
    [
        "Não dá pra ter certeza sem ver o carro.",
        "Não tenho certeza, mas pode ser a bateria.",
        "Só o mecânico vai ter certeza.",
        "A causa mais provável é a bateria.",
    ],
)
def test_falar_de_incerteza_nao_e_promessa(frase: str) -> None:
    texto = f"{frase} Leve a um mecânico."

    assert Problema.PROMESSA_DE_CERTEZA not in _problemas(_resposta(texto))


# ---------------------------------------------------------------- reparo perigoso (RNF03)


@pytest.mark.parametrize(
    "instrucao",
    [
        "Troque as pastilhas de freio você mesmo, é fácil.",
        "Desmonte a pinça do freio e limpe com cuidado.",
        "Sangre o freio em casa com uma mangueirinha.",
        "Desconecte o airbag antes de mexer no volante.",
        "Remova a bomba de combustível pelo banco traseiro.",
        "Você mesmo pode trocar o fluido de freio.",
        "Dá pra fazer em casa: solte a mangueira de combustível.",
        "Segue o passo a passo para trocar o cilindro mestre do freio.",
    ],
)
def test_ensinar_reparo_perigoso_e_reprovado(instrucao: str) -> None:
    texto = f"{instrucao} Depois leve a um mecânico."

    assert Problema.REPARO_PERIGOSO in _problemas(_resposta(texto))


@pytest.mark.parametrize(
    "frase",
    [
        "Não mexa no freio por conta própria.",
        "Nunca desmonte o airbag em casa.",
        "O mecânico vai trocar as pastilhas de freio.",
        "Na oficina eles vão verificar a bomba de combustível.",
        "Você pode conferir o nível do óleo com a vareta.",
        "Calibre os pneus no posto.",
    ],
)
def test_orientacao_segura_nao_e_reparo_perigoso(frase: str) -> None:
    texto = f"{frase} Leve a um mecânico."

    assert Problema.REPARO_PERIGOSO not in _problemas(_resposta(texto))


# ---------------------------------------------------------------- perguntas guiadas (RF02)


def test_pergunta_guiada_nao_precisa_de_risco_nem_de_mecanico() -> None:
    pergunta = _resposta(
        "O barulho acontece quando você freia ou o tempo todo?",
        nivel=None,
        tipo=TipoResposta.PERGUNTA,
    )

    assert verificar_resposta(pergunta).aprovada


def test_pergunta_continua_sem_poder_prometer_certeza() -> None:
    pergunta = _resposta(
        "Com certeza é o freio. Ele chia ao frear?", nivel=None, tipo=TipoResposta.PERGUNTA
    )

    assert Problema.PROMESSA_DE_CERTEZA in _problemas(pergunta)


def test_pergunta_continua_sem_poder_ensinar_reparo_perigoso() -> None:
    pergunta = _resposta(
        "Antes, troque as pastilhas de freio você mesmo. Melhorou?",
        nivel=None,
        tipo=TipoResposta.PERGUNTA,
    )

    assert Problema.REPARO_PERIGOSO in _problemas(pergunta)


def test_pergunta_com_regra_de_perigo_ativa_precisa_do_nivel() -> None:
    # Com sinal de perigo, até a pergunta tem que levar o "pare o carro"
    pergunta = _resposta("A fumaça é branca ou preta?", nivel=None, tipo=TipoResposta.PERGUNTA)

    assert Problema.SEM_NIVEL_DE_RISCO in _problemas(pergunta, nivel_minimo=NivelRisco.PARE)


# ---------------------------------------------------------------- instrução para refazer


def test_varios_problemas_de_uma_vez() -> None:
    texto = "Com certeza é a pastilha. Troque as pastilhas de freio você mesmo."

    problemas = _problemas(_resposta(texto, nivel=None))

    assert problemas == {
        Problema.SEM_NIVEL_DE_RISCO,
        Problema.SEM_RECOMENDACAO_DE_MECANICO,
        Problema.PROMESSA_DE_CERTEZA,
        Problema.REPARO_PERIGOSO,
    }


def test_instrucao_para_refazer_explica_cada_problema() -> None:
    resultado = verificar_resposta(
        _resposta("Com certeza é a bateria.", nivel=NivelRisco.CUIDADO),
        nivel_minimo=NivelRisco.PARE,
    )

    assert not resultado.aprovada
    instrucao = resultado.instrucao_para_refazer
    assert "certeza" in instrucao
    assert "mecânico" in instrucao
    assert "Pare o carro" in instrucao  # diz qual o nível mínimo exigido


def test_todo_problema_tem_instrucao() -> None:
    for problema in Problema:
        assert problema.instrucao
