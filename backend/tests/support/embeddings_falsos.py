"""Embeddings falsos para os testes: sem rede, sem custo e determinísticos.

Cada palavra (minúscula, sem acento, com 4 letras ou mais) cai numa posição do
vetor pelo hash. Textos que dividem palavras ficam parecidos, então a busca no
pgvector de verdade funciona nos testes: "pedal do freio mole" acha o texto do
pedal do freio.
"""

import hashlib
import math
import re
from collections.abc import Sequence

from app.core.config import EMBEDDING_DIMENSIONS
from app.domain.texto import normalizar

_PALAVRA = re.compile(r"[a-z0-9]{4,}")


def vetor_falso(texto: str) -> list[float]:
    vetor = [0.0] * EMBEDDING_DIMENSIONS
    for palavra in _PALAVRA.findall(normalizar(texto)):
        posicao = int.from_bytes(hashlib.sha256(palavra.encode()).digest()[:4], "big")
        vetor[posicao % EMBEDDING_DIMENSIONS] += 1.0
    norma = math.sqrt(sum(x * x for x in vetor)) or 1.0
    return [x / norma for x in vetor]


class EmbeddingsFalsos:
    def __init__(self) -> None:
        self.documentos: list[str] = []
        self.consultas: list[str] = []

    async def vetores_de_documentos(self, textos: Sequence[str]) -> list[list[float]]:
        self.documentos.extend(textos)
        return [vetor_falso(t) for t in textos]

    async def vetor_de_consulta(self, texto: str) -> list[float]:
        self.consultas.append(texto)
        return vetor_falso(texto)
