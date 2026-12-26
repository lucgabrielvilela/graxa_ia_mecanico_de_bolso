"""Oficinas encontradas no mapa (RF06)."""

from pydantic import BaseModel, ConfigDict

from app.domain.geo import Ponto, distancia_legivel

SEM_NOME = "Oficina sem nome no mapa"


class Oficina(BaseModel):
    """Uma oficina do OpenStreetMap. Só tem o que alguém cadastrou lá: o resto fica None."""

    model_config = ConfigDict(frozen=True)

    id: str  # "node/123", "way/456": também monta o link do mapa
    nome: str
    ponto: Ponto
    distancia_m: float
    endereco: str | None = None
    telefone: str | None = None
    horario: str | None = None
    tipo: str = "oficina"  # oficina, borracharia, autoelétrica...

    @property
    def link(self) -> str:
        return f"https://www.openstreetmap.org/{self.id}"

    @property
    def distancia(self) -> str:
        return distancia_legivel(self.distancia_m)


class ResultadoOficinas(BaseModel):
    """As oficinas perto de um ponto, mais perto primeiro."""

    model_config = ConfigDict(frozen=True)

    lugar: str | None  # cidade ou bairro, quando o mapa sabe dizer
    centro: Ponto
    raio_m: int
    oficinas: list[Oficina]
