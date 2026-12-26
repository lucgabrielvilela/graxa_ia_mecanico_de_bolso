"""Oficinas perto do usuário (RF06): pela localização do navegador ou por um lugar digitado."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.api.deps import Usuario, get_limites
from app.domain.geo import Ponto
from app.domain.oficinas import Oficina, ResultadoOficinas
from app.services.limites import Limites
from app.services.mapa import ErroMapa
from app.services.oficinas import BuscaDeOficinas

router = APIRouter(prefix="/api", tags=["oficinas"])

FALTA_O_LUGAR = "Mande a localização (lat e lon) ou o nome da cidade ou do bairro."
LUGAR_NAO_ENCONTRADO = "Não achei esse lugar no mapa. Tenta com o nome da cidade e o estado."
MAPA_FORA_DO_AR = "O mapa não respondeu agora. Tenta de novo daqui a pouco."
# A política do OpenStreetMap pede o crédito onde os dados aparecem
CREDITO = "Dados do mapa © colaboradores do OpenStreetMap"


class OficinaResposta(BaseModel):
    id: str
    nome: str
    tipo: str
    lat: float
    lon: float
    distancia_m: float
    distancia: str
    endereco: str | None
    telefone: str | None
    horario: str | None
    link: str

    @classmethod
    def de(cls, oficina: Oficina) -> "OficinaResposta":
        return cls(
            id=oficina.id,
            nome=oficina.nome,
            tipo=oficina.tipo,
            lat=oficina.ponto.lat,
            lon=oficina.ponto.lon,
            distancia_m=oficina.distancia_m,
            distancia=oficina.distancia,
            endereco=oficina.endereco,
            telefone=oficina.telefone,
            horario=oficina.horario,
            link=oficina.link,
        )


class Onde(BaseModel):
    """Onde procurar: a localização do navegador ou um lugar digitado."""

    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    lugar: str | None = Field(default=None, min_length=2, max_length=120)

    @property
    def ponto(self) -> Ponto | None:
        if self.lat is None or self.lon is None:
            return None
        return Ponto(lat=self.lat, lon=self.lon)


class OficinasResposta(BaseModel):
    lugar: str | None
    raio_m: int
    oficinas: list[OficinaResposta]
    credito: str = CREDITO


def get_oficinas(request: Request) -> BuscaDeOficinas:
    oficinas: BuscaDeOficinas = request.app.state.oficinas
    return oficinas


@router.get("/oficinas")
async def oficinas_perto(
    usuario: Usuario,
    busca: Annotated[BuscaDeOficinas, Depends(get_oficinas)],
    limites: Annotated[Limites, Depends(get_limites)],
    onde: Annotated[Onde, Query()],
) -> OficinasResposta:
    ponto = onde.ponto
    lugar = (onde.lugar or "").strip()
    if ponto is None and not lugar:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, FALTA_O_LUGAR)
    aviso = await limites.busca(usuario)
    if aviso is not None:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, aviso)

    try:
        resultado: ResultadoOficinas | None
        if ponto is not None:
            resultado = await busca.perto(ponto)
        else:
            resultado = await busca.no_lugar(lugar)
    except ErroMapa as erro:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, MAPA_FORA_DO_AR) from erro
    if resultado is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, LUGAR_NAO_ENCONTRADO)
    return OficinasResposta(
        lugar=resultado.lugar,
        raio_m=resultado.raio_m,
        oficinas=[OficinaResposta.de(o) for o in resultado.oficinas],
    )
