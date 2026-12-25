"""Trechos da base de conhecimento no pgvector."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.conhecimento import Trecho
from app.domain.risco import NivelRisco
from app.repositories.models import KnowledgeChunk


@dataclass(frozen=True)
class TrechoEncontrado:
    id: str
    texto_id: str
    titulo: str
    secao: str
    risco: NivelRisco
    conteudo: str
    fontes: tuple[str, ...]
    similaridade: float


@dataclass(frozen=True)
class VersaoSalva:
    hash: str
    modelo: str


class RepositorioConhecimento:
    def __init__(self, sessao: AsyncSession) -> None:
        self._sessao = sessao

    async def versoes(self) -> dict[str, VersaoSalva]:
        linhas = await self._sessao.execute(
            select(KnowledgeChunk.id, KnowledgeChunk.content_hash, KnowledgeChunk.embedding_model)
        )
        return {id_: VersaoSalva(hash_, modelo) for id_, hash_, modelo in linhas}

    async def salvar(
        self, trechos: Sequence[Trecho], vetores: Sequence[list[float]], modelo: str
    ) -> None:
        if len(trechos) != len(vetores):
            raise ValueError("cada trecho precisa de exatamente um vetor")
        if not trechos:
            return
        valores = [
            {
                "id": t.id,
                "text_id": t.texto_id,
                "title": t.titulo,
                "category": t.categoria,
                "section": t.secao,
                "risk": t.risco.value,
                "content": t.conteudo,
                "sources": list(t.fontes),
                "content_hash": t.hash,
                "embedding_model": modelo,
                "embedding": vetor,
            }
            for t, vetor in zip(trechos, vetores, strict=True)
        ]
        comando = insert(KnowledgeChunk).values(valores)
        atualizar = {c: comando.excluded[c] for c in valores[0] if c != "id"}
        await self._sessao.execute(
            comando.on_conflict_do_update(index_elements=["id"], set_=atualizar)
        )

    async def apagar_fora_de(self, ids: Collection[str]) -> int:
        """Apaga os trechos de textos ou seções que saíram da base."""
        resultado = await self._sessao.execute(
            delete(KnowledgeChunk).where(KnowledgeChunk.id.not_in(list(ids)))
        )
        return int(resultado.rowcount)  # type: ignore[attr-defined]

    async def buscar(self, vetor: list[float], limite: int) -> list[TrechoEncontrado]:
        distancia = KnowledgeChunk.embedding.cosine_distance(vetor)
        linhas = await self._sessao.execute(
            select(KnowledgeChunk, distancia.label("distancia")).order_by(distancia).limit(limite)
        )
        return [
            TrechoEncontrado(
                id=chunk.id,
                texto_id=chunk.text_id,
                titulo=chunk.title,
                secao=chunk.section,
                risco=NivelRisco(chunk.risk),
                conteudo=chunk.content,
                fontes=tuple(chunk.sources),
                similaridade=1 - float(dist),
            )
            for chunk, dist in linhas
        ]
