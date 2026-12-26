import pytest

from app.domain.geo import Ponto, distancia_legivel, distancia_m

RECIFE = Ponto(lat=-8.0476, lon=-34.877)
GARANHUNS = Ponto(lat=-8.8906, lon=-36.4931)


def test_distancia_entre_cidades_bate_com_o_mapa() -> None:
    # Recife a Garanhuns: uns 200 km em linha reta
    assert 195_000 < distancia_m(RECIFE, GARANHUNS) < 205_000


def test_distancia_de_um_ponto_para_ele_mesmo_e_zero() -> None:
    assert distancia_m(RECIFE, RECIFE) == 0


def test_arredondar_junta_pontos_vizinhos_e_esconde_o_lugar_exato() -> None:
    perto = Ponto(lat=-8.04761234, lon=-34.87704321)

    assert perto.arredondado() == Ponto(lat=-8.05, lon=-34.88)
    assert distancia_m(perto, perto.arredondado()) < 1000


@pytest.mark.parametrize(
    ("metros", "texto"),
    [
        (12, "menos de 50 m"),
        (50, "50 m"),
        (424, "400 m"),
        (949, "950 m"),
        (950, "1,0 km"),
        (12_345, "12,3 km"),
    ],
)
def test_distancia_legivel(metros: float, texto: str) -> None:
    assert distancia_legivel(metros) == texto
