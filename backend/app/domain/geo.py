"""Pontos no mapa e distância entre eles (RF06)."""

import math

from pydantic import BaseModel, ConfigDict, Field

RAIO_DA_TERRA_M = 6_371_000
# Abaixo disto a distância vai em metros, de 50 em 50; acima, em km com uma casa
PASSO_EM_METROS = 50
ATE_METROS = 950


class Ponto(BaseModel):
    model_config = ConfigDict(frozen=True)

    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)

    def arredondado(self, casas: int = 2) -> "Ponto":
        """Com 2 casas, pontos a menos de ~1 km caem no mesmo lugar: é o que vai para o cache.

        Também evita guardar a localização exata de quem pesquisou.
        """
        return Ponto(lat=round(self.lat, casas), lon=round(self.lon, casas))


def distancia_m(a: Ponto, b: Ponto) -> float:
    """Distância em linha reta (fórmula de haversine), em metros."""
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    dlat = lat2 - lat1
    dlon = math.radians(b.lon - a.lon)
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * RAIO_DA_TERRA_M * math.asin(math.sqrt(h))


def distancia_legivel(metros: float) -> str:
    if metros < PASSO_EM_METROS:
        return f"menos de {PASSO_EM_METROS} m"
    if metros < ATE_METROS:
        return f"{round(metros / PASSO_EM_METROS) * PASSO_EM_METROS:.0f} m"
    # Arredonda em metros antes de formatar: 950 m dá "1,0 km", e não "0,9" (float)
    km = round(metros / 100) / 10
    return f"{km:.1f} km".replace(".", ",")
