"""Regras fixas de risco (RNF02).

Estes testes são a especificação da regra mais importante do projeto: sinais de
perigo disparam "pare o carro" sem depender do LLM.
"""

import pytest

from app.domain.risco import (
    NivelRisco,
    Sinal,
    avaliar_risco,
    detectar_sinais,
)


def _sinais(texto: str) -> set[Sinal]:
    return {detectado.sinal for detectado in detectar_sinais(texto)}


# ---------------------------------------------------------------- sinais de perigo


@pytest.mark.parametrize(
    "texto",
    [
        "o freio está falhando",
        "meu freio não pega direito",
        "fiquei sem freio na descida",
        "o pedal do freio foi até o fundo",
        "pedal do freio mole",
        "o pedal de freio está baixo",
        "o carro não para quando eu freio",
        "o freio parou de funcionar",
    ],
)
def test_detecta_freio_falhando(texto: str) -> None:
    assert Sinal.FREIO_FALHANDO in _sinais(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "a direção ficou pesada de repente",
        "do nada a direção endureceu",
        "o volante travou",
        "a direção travou na curva",
        "direção pesada do nada",
    ],
)
def test_detecta_direcao_pesada_de_repente(texto: str) -> None:
    assert Sinal.DIRECAO_PESADA_DE_REPENTE in _sinais(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "o motor está superaquecendo",
        "deu superaquecimento",
        "o carro está esquentando muito",
        "o ponteiro da temperatura foi pro vermelho",
        "a temperatura subiu demais",
        "a água do radiador está fervendo",
        "acendeu a luz da temperatura",
        "está saindo vapor do capô",
    ],
)
def test_detecta_superaquecimento(texto: str) -> None:
    assert Sinal.SUPERAQUECIMENTO in _sinais(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "acendeu a luz do óleo",
        "a luz de óleo ficou acesa",
        "apareceu a luz da pressão do óleo",
        "a lâmpada do óleo está piscando",
        "a luz vermelha do óleo acendeu",
    ],
)
def test_detecta_luz_de_oleo(texto: str) -> None:
    assert Sinal.LUZ_DE_OLEO in _sinais(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "tem cheiro de gasolina dentro do carro",
        "sinto um cheiro forte de combustível",
        "cheiro de etanol na garagem",
        "está vazando gasolina embaixo do carro",
        "vazamento de combustível",
    ],
)
def test_detecta_cheiro_de_combustivel(texto: str) -> None:
    assert Sinal.CHEIRO_DE_COMBUSTIVEL in _sinais(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "está saindo fumaça do motor",
        "o carro está fumaçando",
        "tem fumaça saindo do capô",
        "começou a pegar fogo",
        "vi chamas embaixo do carro",
    ],
)
def test_detecta_fumaca_ou_fogo(texto: str) -> None:
    assert Sinal.FUMACA_OU_FOGO in _sinais(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "a luz da injeção está piscando",
        "a luz do motor começou a piscar",
        "luz amarela do motor piscando sem parar",
        "a injeção piscando e o carro tremendo",
    ],
)
def test_detecta_luz_de_injecao_piscando(texto: str) -> None:
    assert Sinal.LUZ_DE_INJECAO_PISCANDO in _sinais(texto)


def test_luz_de_injecao_acesa_parada_nao_e_perigo() -> None:
    assert Sinal.LUZ_DE_INJECAO_PISCANDO not in _sinais("a luz da injeção está acesa")


# ---------------------------------------------------------------- sinais de atenção


@pytest.mark.parametrize(
    ("texto", "sinal"),
    [
        ("a direção está pesada", Sinal.DIRECAO_PESADA),
        ("o freio está fazendo barulho", Sinal.BARULHO_NO_FREIO),
        ("o freio chia quando eu paro", Sinal.BARULHO_NO_FREIO),
        ("o carro puxa pro lado quando freio", Sinal.CARRO_PUXANDO),
        ("acendeu a luz da injeção", Sinal.LUZ_DE_INJECAO),
        ("a luz do motor está acesa", Sinal.LUZ_DE_INJECAO),
        ("o motor está falhando", Sinal.MOTOR_FALHANDO),
        ("o volante está tremendo", Sinal.VOLANTE_TREMENDO),
        ("tem um vazamento embaixo do carro", Sinal.VAZAMENTO),
        ("acendeu a luz da bateria", Sinal.LUZ_DE_BATERIA),
        ("sinto cheiro de queimado", Sinal.CHEIRO_DE_QUEIMADO),
    ],
)
def test_detecta_sinais_de_atencao(texto: str, sinal: Sinal) -> None:
    assert sinal in _sinais(texto)


# ---------------------------------------------------------------- normalização


@pytest.mark.parametrize(
    "texto",
    [
        "SAINDO FUMAÇA DO MOTOR",
        "saindo fumaca do motor",  # sem acento, como muita gente digita
        "saindo   fumaça\n do motor",
    ],
)
def test_ignora_maiusculas_acentos_e_espacos(texto: str) -> None:
    assert Sinal.FUMACA_OU_FOGO in _sinais(texto)


# ---------------------------------------------------------------- negação


@pytest.mark.parametrize(
    ("texto", "sinal"),
    [
        ("não tem fumaça nenhuma", Sinal.FUMACA_OU_FOGO),
        ("sem fumaça e sem barulho", Sinal.FUMACA_OU_FOGO),
        ("não sinto cheiro de gasolina", Sinal.CHEIRO_DE_COMBUSTIVEL),
        ("a luz do óleo não acendeu", Sinal.LUZ_DE_OLEO),
        ("a luz do óleo está apagada", Sinal.LUZ_DE_OLEO),
        ("não está esquentando", Sinal.SUPERAQUECIMENTO),
    ],
)
def test_negacao_clara_nao_dispara(texto: str, sinal: Sinal) -> None:
    assert sinal not in _sinais(texto)


def test_negacao_de_um_sinal_nao_esconde_outro() -> None:
    sinais = _sinais("não tem fumaça, mas acendeu a luz do óleo")

    assert Sinal.FUMACA_OU_FOGO not in sinais
    assert Sinal.LUZ_DE_OLEO in sinais


def test_nao_do_proprio_sintoma_continua_disparando() -> None:
    # "não" faz parte do sintoma: o freio não pega é perigo
    assert Sinal.FREIO_FALHANDO in _sinais("o freio não está pegando")


# ---------------------------------------------------------------- texto sem sinal


@pytest.mark.parametrize(
    "texto",
    [
        "quero saber quando trocar o óleo",
        "qual o preço de uma pastilha de freio?",
        "o rádio parou de funcionar",
        "o ar-condicionado não gela",
        "",
    ],
)
def test_texto_sem_sinal_nao_detecta_nada(texto: str) -> None:
    assert _sinais(texto) == set()


def test_guarda_o_trecho_que_disparou() -> None:
    [detectado] = detectar_sinais("Bom dia! Hoje cedo acendeu a luz do óleo no painel.")

    assert detectado.sinal is Sinal.LUZ_DE_OLEO
    assert "luz do oleo" in detectado.trecho


# ---------------------------------------------------------------- avaliação


def test_sinal_de_perigo_manda_parar_o_carro() -> None:
    avaliacao = avaliar_risco("saindo fumaça do motor")

    assert avaliacao.nivel is NivelRisco.PARE
    assert avaliacao.disparado_por_regra


def test_sinal_de_atencao_manda_rodar_com_cuidado() -> None:
    assert avaliar_risco("o freio está chiando").nivel is NivelRisco.CUIDADO


def test_sem_sinal_pode_rodar() -> None:
    avaliacao = avaliar_risco("o rádio parou de funcionar")

    assert avaliacao.nivel is NivelRisco.PODE_RODAR
    assert avaliacao.sinais == ()
    assert not avaliacao.disparado_por_regra


def test_varios_sinais_vale_o_mais_grave() -> None:
    avaliacao = avaliar_risco("o freio chia e acendeu a luz do óleo")

    assert avaliacao.nivel is NivelRisco.PARE
    assert {s.sinal for s in avaliacao.sinais} == {Sinal.BARULHO_NO_FREIO, Sinal.LUZ_DE_OLEO}


def test_llm_pode_aumentar_o_risco() -> None:
    avaliacao = avaliar_risco("o rádio parou", nivel_sugerido=NivelRisco.CUIDADO)

    assert avaliacao.nivel is NivelRisco.CUIDADO
    assert not avaliacao.disparado_por_regra


def test_llm_nunca_diminui_o_risco_da_regra() -> None:
    avaliacao = avaliar_risco("saindo fumaça", nivel_sugerido=NivelRisco.PODE_RODAR)

    assert avaliacao.nivel is NivelRisco.PARE


def test_niveis_seguem_a_ordem_de_gravidade() -> None:
    assert NivelRisco.PODE_RODAR < NivelRisco.CUIDADO < NivelRisco.PARE
    assert NivelRisco.PARE > NivelRisco.PODE_RODAR
    assert NivelRisco.CUIDADO <= NivelRisco.CUIDADO <= NivelRisco.PARE
    assert NivelRisco.PARE >= NivelRisco.PARE >= NivelRisco.CUIDADO
    assert max(NivelRisco.CUIDADO, NivelRisco.PARE) is NivelRisco.PARE
    # Pela ordem alfabética do texto, "pare_o_carro" viria antes de "pode_rodar"
    assert NivelRisco.PARE > "pode_rodar"


@pytest.mark.parametrize(
    ("nivel", "rotulo"),
    [
        (NivelRisco.PODE_RODAR, "Pode rodar"),
        (NivelRisco.CUIDADO, "Rode com cuidado"),
        (NivelRisco.PARE, "Pare o carro"),
    ],
)
def test_rotulo_mostrado_ao_usuario(nivel: NivelRisco, rotulo: str) -> None:
    assert nivel.rotulo == rotulo


def test_todo_sinal_tem_regra_e_descricao() -> None:
    for sinal in Sinal:
        assert sinal.descricao
        assert sinal.nivel in (NivelRisco.CUIDADO, NivelRisco.PARE)
