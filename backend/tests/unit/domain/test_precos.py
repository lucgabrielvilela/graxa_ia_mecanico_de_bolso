import pytest

from app.domain.precos import (
    Oferta,
    ResultadoPrecos,
    fala_de,
    palavra_principal,
    precos_no_texto,
    reais,
    sem_fora_da_curva,
)


def _oferta(preco: float, url: str = "https://www.loja.com.br/p/1") -> Oferta:
    return Oferta(titulo="Pastilha", url=url, preco=preco)


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("De R$ 115,14 por R$ 98,45 no Pix", [115.14, 98.45]),
        ("R$1.234,56 à vista", [1234.56]),
        ("Bateria a partir de R$ 280", [280.0]),
        # parcela não é preço, nem com "x de" nem com "x"
        ("R$ 103,63 ou 6x de R$ 17,27 sem juros", [103.63]),
        ("10 x R$ 9,90", []),
        ("12X de R$ 30,00", []),
        # frete grátis, produto esgotado e número absurdo ficam de fora
        ("R$ 0,00 frete R$ 4,99", []),
        ("R$ 999.999,00", []),
        ("sem preço nenhum", []),
    ],
)
def test_precos_no_texto(texto: str, esperado: list[float]) -> None:
    assert precos_no_texto(texto) == esperado


@pytest.mark.parametrize(
    ("valor", "texto"),
    [(98.45, "R$ 98,45"), (1234.5, "R$ 1.234,50"), (7, "R$ 7,00"), (1_000_000, "R$ 1.000.000,00")],
)
def test_reais(valor: float, texto: str) -> None:
    assert reais(valor) == texto


@pytest.mark.parametrize(
    ("item", "palavra"),
    [
        ("pastilha de freio dianteira", "pastilha"),
        ("Troca de embreagem", "embreagem"),
        ("Preço da BATERIA 60Ah", "bateria"),
        ("Óleo 5W30", "oleo"),
        ("kit de 4", None),  # nada diz qual é a peça: aceita qualquer título
    ],
)
def test_palavra_principal(item: str, palavra: str | None) -> None:
    assert palavra_principal(item) == palavra


def test_fala_de_ignora_acento_e_caixa() -> None:
    assert fala_de("Kit EMBREAGEM Valeo", "embreagem")
    assert fala_de("Pastilha de Freio", None)
    assert not fala_de("Sapata Lona Freio Traseira", "pastilha")


def test_loja_e_o_site_sem_www() -> None:
    assert _oferta(10, "https://www.KarHub.com.br/p/123").loja == "karhub.com.br"
    assert _oferta(10, "https://blog.mixauto.com.br/x").loja == "blog.mixauto.com.br"


def test_faixa_do_resultado() -> None:
    assert ResultadoPrecos(consulta="x", ofertas=[_oferta(80), _oferta(30)]).minimo == 30
    assert ResultadoPrecos(consulta="x", ofertas=[_oferta(80), _oferta(30)]).maximo == 80
    vazio = ResultadoPrecos(consulta="x", ofertas=[])
    assert (vazio.minimo, vazio.maximo) == (None, None)


def test_sem_fora_da_curva_tira_outro_produto() -> None:
    ofertas = [_oferta(60), _oferta(70), _oferta(80), _oferta(900), _oferta(10)]

    assert [o.preco for o in sem_fora_da_curva(ofertas)] == [60, 70, 80]
    # Com pouca oferta não dá pra saber quem é o estranho: fica tudo
    assert len(sem_fora_da_curva([_oferta(10), _oferta(900)])) == 2
