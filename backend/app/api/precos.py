"""Preço de peça e de serviço (RF07): a faixa achada na web e de onde veio cada valor."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, StringConstraints

from app.api.deps import Usuario, get_limites
from app.domain.precos import Oferta
from app.services.limites import Limites
from app.services.precos import BuscaDePrecos, ErroBuscaWeb

router = APIRouter(prefix="/api", tags=["precos"])

BUSCA_FORA_DO_AR = "A busca de preço não respondeu agora. Tenta de novo daqui a pouco."
AVISO = (
    "Preços achados em lojas na internet, sem frete nem mão de obra. Na sua cidade pode "
    "ser diferente: peça orçamento em mais de um lugar."
)


Texto = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


class Pergunta(BaseModel):
    item: Annotated[Texto, StringConstraints(min_length=2)] = Field(
        description="A peça ou o serviço"
    )
    carro: Texto | None = Field(default=None, description="Modelo e ano")


class OfertaResposta(BaseModel):
    titulo: str
    loja: str
    url: str
    preco: float

    @classmethod
    def de(cls, oferta: Oferta) -> "OfertaResposta":
        return cls(titulo=oferta.titulo, loja=oferta.loja, url=oferta.url, preco=oferta.preco)


class PrecosResposta(BaseModel):
    consulta: str
    minimo: float | None
    maximo: float | None
    ofertas: list[OfertaResposta]
    aviso: str = AVISO


def get_precos(request: Request) -> BuscaDePrecos:
    precos: BuscaDePrecos = request.app.state.precos
    return precos


@router.get("/precos")
async def consultar_precos(
    usuario: Usuario,
    busca: Annotated[BuscaDePrecos, Depends(get_precos)],
    limites: Annotated[Limites, Depends(get_limites)],
    pergunta: Annotated[Pergunta, Query()],
) -> PrecosResposta:
    aviso = await limites.preco(usuario)
    if aviso is not None:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, aviso)
    try:
        resultado = await busca.consultar(pergunta.item, pergunta.carro or None)
    except ErroBuscaWeb as erro:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, BUSCA_FORA_DO_AR) from erro
    return PrecosResposta(
        consulta=resultado.consulta,
        minimo=resultado.minimo,
        maximo=resultado.maximo,
        ofertas=[OfertaResposta.de(o) for o in resultado.ofertas],
    )
