import pytest

from app.domain.comparacao import (
    Fonte,
    Referencia,
    Veredito,
    chave_do_item,
    cidade_chave,
    comparar,
    faixa_da_cidade,
    mediana,
)


@pytest.mark.parametrize(
    ("descricao", "chave"),
    [
        ("Jogo pastilha freio dianteira Cobreq", "pastilha freio"),
        ("Pastilha de freio", "pastilha freio"),
        ("PASTILHA FREIO DIANT.", "pastilha freio"),
        ("Mão de obra troca de óleo", "oleo"),
        ("Kit embreagem LUK", "embreagem"),  # marca curta não entra
        ("Disco (un R$ 165,00)", "disco"),
        ("Kit 2 un", None),
    ],
)
def test_chave_do_item(descricao: str, chave: str | None) -> None:
    assert chave_do_item(descricao) == chave


@pytest.mark.parametrize("cidade", ["Garanhuns/PE", "Garanhuns - PE", "garanhuns", "GARANHUNS, PE"])
def test_cidade_chave(cidade: str) -> None:
    assert cidade_chave(cidade) == "garanhuns"


def test_faixa_da_cidade_e_o_miolo_dos_precos() -> None:
    assert faixa_da_cidade([100.0, 120.0]) is None
    faixa = faixa_da_cidade([100.0, 110.0, 120.0, 130.0, 900.0])
    assert faixa == Referencia(fonte=Fonte.CIDADE, minimo=110.0, maximo=130.0, amostras=5)
    assert mediana([100.0, 110.0, 900.0]) == 110.0


REFERENCIA = Referencia(fonte=Fonte.INTERNET, minimo=100, maximo=200, amostras=4)


@pytest.mark.parametrize(
    ("valor", "veredito"),
    [
        (89.0, Veredito.ABAIXO),
        (91.0, Veredito.DENTRO),
        (150.0, Veredito.DENTRO),
        (219.0, Veredito.DENTRO),
        (221.0, Veredito.ACIMA),
    ],
)
def test_comparar_com_folga_de_10_por_cento(valor: float, veredito: Veredito) -> None:
    assert comparar(valor, REFERENCIA) is veredito


def test_sem_referencia_nao_da_veredito() -> None:
    assert comparar(150.0, None) is Veredito.SEM_BASE
