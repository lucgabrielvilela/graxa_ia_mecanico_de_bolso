"""Ingestão: leva os textos da pasta knowledge/ para o pgvector.

Pode rodar quantas vezes quiser: só calcula o vetor dos trechos novos ou que
mudaram (pelo hash do conteúdo e pelo modelo), e apaga os que saíram da base.
Com a base igual, não chama a API nenhuma vez.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.conhecimento import TextoConhecimento
from app.repositories.conhecimento import RepositorioConhecimento
from app.services.embeddings import GeradorDeVetores

logger = logging.getLogger(__name__)

PASTA_CONHECIMENTO = Path(__file__).resolve().parents[2] / "knowledge"


@dataclass(frozen=True)
class ResultadoIngestao:
    calculados: int
    iguais: int
    removidos: int


async def ingerir(
    base: list[TextoConhecimento],
    gerador: GeradorDeVetores,
    sessoes: async_sessionmaker[AsyncSession],
    modelo: str,
) -> ResultadoIngestao:
    trechos = [trecho for texto in base for trecho in texto.trechos()]

    async with sessoes() as sessao:
        salvos = await RepositorioConhecimento(sessao).versoes()
    pendentes = [
        t
        for t in trechos
        if (v := salvos.get(t.id)) is None or v.hash != t.hash or v.modelo != modelo
    ]

    # A chamada à API fica fora da transação, para não segurar conexão aberta esperando a rede
    vetores = await gerador.vetores_de_documentos([t.conteudo for t in pendentes])

    async with sessoes.begin() as sessao:
        repositorio = RepositorioConhecimento(sessao)
        await repositorio.salvar(pendentes, vetores, modelo)
        removidos = await repositorio.apagar_fora_de([t.id for t in trechos])

    resultado = ResultadoIngestao(
        calculados=len(pendentes), iguais=len(trechos) - len(pendentes), removidos=removidos
    )
    logger.info(
        "Base de conhecimento atualizada",
        extra={
            "calculados": resultado.calculados,
            "iguais": resultado.iguais,
            "removidos": resultado.removidos,
        },
    )
    return resultado
