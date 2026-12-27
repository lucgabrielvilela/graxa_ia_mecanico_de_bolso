"""Comparação de um orçamento com preços de referência (RF10): acima, dentro ou abaixo.

A referência vem primeiro da base da cidade (orçamentos que outros usuários conferiram).
Se a cidade ainda tem pouco, a peça é comparada com o preço de loja na internet; mão de
obra não tem como, e fica "sem base".
"""

import re
from enum import StrEnum
from statistics import median, quantiles

from pydantic import BaseModel, ConfigDict

from app.domain.texto import normalizar

# Com menos que isso a "faixa da cidade" seria o preço de uma ou duas oficinas
MINIMO_DE_AMOSTRAS = 3
# Folga antes de dizer acima ou abaixo: 10% é diferença de oficina, não de preço
FOLGA = 0.10
# Palavras que não dizem o que é o item: "Jogo de pastilha" é sobre a pastilha
_GENERICAS = frozenset(
    {
        "jogo",
        "kit",
        "troca",
        "trocar",
        "servico",
        "mao",
        "obra",
        "peca",
        "pecas",
        "conjunto",
        "unidade",
        "para",
        "com",
        "dianteiro",
        "dianteira",
        "traseiro",
        "traseira",
        "original",
    }
)
TAMANHO_MINIMO = 4
PALAVRAS_DA_CHAVE = 2


class Veredito(StrEnum):
    ABAIXO = "abaixo"
    DENTRO = "dentro"
    ACIMA = "acima"
    SEM_BASE = "sem_base"


class Fonte(StrEnum):
    CIDADE = "cidade"
    INTERNET = "internet"


class Referencia(BaseModel):
    model_config = ConfigDict(frozen=True)

    fonte: Fonte
    minimo: float
    maximo: float
    amostras: int


def chave_do_item(descricao: str) -> str | None:
    """As duas palavras que dizem o que é o item: "Jogo pastilha freio Cobreq" -> "pastilha freio".

    Junta o mesmo item escrito de jeitos diferentes por oficinas diferentes.
    """
    palavras = [
        p
        for p in re.findall(r"[a-z]+", normalizar(descricao))
        if len(p) >= TAMANHO_MINIMO and p not in _GENERICAS
    ]
    return " ".join(palavras[:PALAVRAS_DA_CHAVE]) or None


def cidade_chave(cidade: str) -> str:
    """ "Garanhuns/PE", "Garanhuns - PE" e "garanhuns" são a mesma cidade."""
    nome = re.split(r"[/,]| - ", cidade)[0]
    return normalizar(nome)


def faixa_da_cidade(valores: list[float]) -> Referencia | None:
    """O miolo dos preços da cidade (do primeiro ao terceiro quartil), se houver amostras."""
    if len(valores) < MINIMO_DE_AMOSTRAS:
        return None
    primeiro, _, terceiro = quantiles(valores, n=4, method="inclusive")
    return Referencia(
        fonte=Fonte.CIDADE,
        minimo=round(primeiro, 2),
        maximo=round(terceiro, 2),
        amostras=len(valores),
    )


def mediana(valores: list[float]) -> float:
    return round(median(valores), 2)


def comparar(valor: float, referencia: Referencia | None) -> Veredito:
    if referencia is None:
        return Veredito.SEM_BASE
    if valor > referencia.maximo * (1 + FOLGA):
        return Veredito.ACIMA
    if valor < referencia.minimo * (1 - FOLGA):
        return Veredito.ABAIXO
    return Veredito.DENTRO
