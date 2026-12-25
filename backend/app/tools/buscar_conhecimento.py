"""Ferramenta buscar_conhecimento: o agente consulta a base curada (RAG).

Devolve ao LLM os trechos mais parecidos com o sintoma, com o nível de risco e
as fontes, e guarda os mesmos dados como artefato para a tela mostrar as fontes.
Se a busca falhar, o agente segue sem a base, sem derrubar a conversa.
"""

import logging
from typing import Any, Protocol

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.repositories.conhecimento import RepositorioConhecimento, TrechoEncontrado
from app.services.embeddings import GeradorDeVetores
from app.services.llm import ErroLLM

logger = logging.getLogger(__name__)

NOME = "buscar_conhecimento"
DESCRICAO = (
    "Busca na base curada do Graxa.ia trechos de guias sobre um sintoma de carro: "
    "perguntas que o mecânico faria, causas prováveis, nível de risco e o que a "
    "oficina verifica. Use antes de sugerir causas. Escreva a consulta com o "
    "sintoma em palavras simples, por exemplo 'pedal do freio mole e indo até o fundo'."
)
NADA_ENCONTRADO = (
    "A base não tem nada parecido com esse sintoma. Não invente causas: faça mais "
    "perguntas ou diga que o mecânico precisa ver o carro."
)
BASE_INDISPONIVEL = (
    "A base de conhecimento está indisponível agora. Responda com cautela, sem "
    "afirmar causas, e recomende levar o carro a um mecânico."
)


class EntradaBusca(BaseModel):
    consulta: str = Field(
        min_length=3, max_length=500, description="O sintoma descrito em palavras simples"
    )


class Buscador(Protocol):
    async def buscar(self, consulta: str) -> list[TrechoEncontrado]: ...


class BuscadorConhecimento:
    def __init__(
        self,
        gerador: GeradorDeVetores,
        sessoes: async_sessionmaker[AsyncSession],
        *,
        limite: int,
        similaridade_minima: float,
    ) -> None:
        self._gerador = gerador
        self._sessoes = sessoes
        self._limite = limite
        self._similaridade_minima = similaridade_minima

    async def buscar(self, consulta: str) -> list[TrechoEncontrado]:
        vetor = await self._gerador.vetor_de_consulta(consulta)
        async with self._sessoes() as sessao:
            trechos = await RepositorioConhecimento(sessao).buscar(vetor, self._limite)
        return [t for t in trechos if t.similaridade >= self._similaridade_minima]


def formatar(trechos: list[TrechoEncontrado]) -> str:
    if not trechos:
        return NADA_ENCONTRADO
    blocos = []
    for t in trechos:
        fontes = "\n".join(f"- {f}" for f in t.fontes)
        blocos.append(
            f"### {t.titulo} ({t.secao})\n"
            f"Risco no pior caso: {t.risco.rotulo}\n\n"
            f"{t.conteudo}\n\nFontes:\n{fontes}"
        )
    return "\n\n---\n\n".join(blocos)


def criar_ferramenta(buscador: Buscador) -> BaseTool:
    async def buscar_conhecimento(consulta: str) -> tuple[str, list[dict[str, Any]]]:
        try:
            trechos = await buscador.buscar(consulta)
        except ErroLLM as erro:
            logger.warning("RAG: busca falhou", extra={"erro": type(erro).__name__})
            return BASE_INDISPONIVEL, []
        artefato = [
            {
                "id": t.id,
                "titulo": t.titulo,
                "secao": t.secao,
                "similaridade": round(t.similaridade, 3),
                "fontes": list(t.fontes),
            }
            for t in trechos
        ]
        return formatar(trechos), artefato

    return StructuredTool.from_function(
        coroutine=buscar_conhecimento,
        name=NOME,
        description=DESCRICAO,
        args_schema=EntradaBusca,
        response_format="content_and_artifact",
    )
