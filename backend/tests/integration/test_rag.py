"""RAG de ponta a ponta no Postgres + pgvector de verdade, com embeddings falsos."""

from collections.abc import AsyncIterator
from dataclasses import replace

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.domain.conhecimento import TextoConhecimento, carregar_base
from app.repositories.conhecimento import RepositorioConhecimento
from app.repositories.models import KnowledgeChunk
from app.services.ingestao_conhecimento import PASTA_CONHECIMENTO, ingerir
from app.tools.buscar_conhecimento import BuscadorConhecimento
from tests.support.embeddings_falsos import EmbeddingsFalsos

MODELO = "modelo-falso"
BASE = carregar_base(PASTA_CONHECIMENTO)
TRECHOS_POR_TEXTO = 5


@pytest.fixture
async def sessoes(migrated_database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(migrated_database_url)
    fabrica = async_sessionmaker(engine, expire_on_commit=False)
    async with fabrica.begin() as sessao:
        await sessao.execute(delete(KnowledgeChunk))
    yield fabrica
    await engine.dispose()


async def _contar(sessoes: async_sessionmaker[AsyncSession]) -> int:
    async with sessoes() as sessao:
        return int(await sessao.scalar(select(func.count()).select_from(KnowledgeChunk)) or 0)


def _mudar_sintoma(texto: TextoConhecimento, novo: str) -> TextoConhecimento:
    return replace(texto, secoes=texto.secoes | {"Sintoma": novo})


async def test_ingere_a_base_inteira(sessoes: async_sessionmaker[AsyncSession]) -> None:
    gerador = EmbeddingsFalsos()

    resultado = await ingerir(BASE, gerador, sessoes, MODELO)

    assert resultado.calculados == len(BASE) * TRECHOS_POR_TEXTO
    assert (resultado.iguais, resultado.removidos) == (0, 0)
    assert await _contar(sessoes) == len(BASE) * TRECHOS_POR_TEXTO


async def test_rodar_de_novo_nao_chama_a_api(sessoes: async_sessionmaker[AsyncSession]) -> None:
    await ingerir(BASE, EmbeddingsFalsos(), sessoes, MODELO)
    gerador = EmbeddingsFalsos()

    resultado = await ingerir(BASE, gerador, sessoes, MODELO)

    assert resultado.calculados == 0
    assert resultado.iguais == len(BASE) * TRECHOS_POR_TEXTO
    assert gerador.documentos == []


async def test_so_recalcula_o_trecho_que_mudou(sessoes: async_sessionmaker[AsyncSession]) -> None:
    await ingerir(BASE, EmbeddingsFalsos(), sessoes, MODELO)
    gerador = EmbeddingsFalsos()
    base = [_mudar_sintoma(BASE[0], "Texto revisado"), *BASE[1:]]

    resultado = await ingerir(base, gerador, sessoes, MODELO)

    assert resultado.calculados == 1
    assert gerador.documentos == [f"{BASE[0].titulo}: Sintoma\n\nTexto revisado"]


async def test_trocar_de_modelo_recalcula_tudo(sessoes: async_sessionmaker[AsyncSession]) -> None:
    await ingerir(BASE, EmbeddingsFalsos(), sessoes, MODELO)

    resultado = await ingerir(BASE, EmbeddingsFalsos(), sessoes, "outro-modelo")

    assert resultado.calculados == len(BASE) * TRECHOS_POR_TEXTO


async def test_texto_que_saiu_da_base_e_apagado(sessoes: async_sessionmaker[AsyncSession]) -> None:
    await ingerir(BASE, EmbeddingsFalsos(), sessoes, MODELO)

    resultado = await ingerir(BASE[1:], EmbeddingsFalsos(), sessoes, MODELO)

    assert resultado.removidos == TRECHOS_POR_TEXTO
    assert await _contar(sessoes) == (len(BASE) - 1) * TRECHOS_POR_TEXTO


async def test_salvar_exige_um_vetor_por_trecho(
    sessoes: async_sessionmaker[AsyncSession],
) -> None:
    async with sessoes() as sessao:
        with pytest.raises(ValueError, match="um vetor"):
            await RepositorioConhecimento(sessao).salvar(BASE[0].trechos(), [], MODELO)


@pytest.mark.parametrize(
    ("consulta", "texto_esperado"),
    [
        ("o pedal do freio está mole e vai até o fundo", "freio-pedal-mole"),
        ("acendeu a luz vermelha do óleo no painel", "fluidos-luz-de-oleo"),
        ("o volante treme na estrada, balanceamento", "direcao-volante-tremendo"),
    ],
)
async def test_busca_acha_o_texto_do_sintoma(
    sessoes: async_sessionmaker[AsyncSession], consulta: str, texto_esperado: str
) -> None:
    await ingerir(BASE, EmbeddingsFalsos(), sessoes, MODELO)
    buscador = BuscadorConhecimento(EmbeddingsFalsos(), sessoes, limite=3, similaridade_minima=0.1)

    trechos = await buscador.buscar(consulta)

    assert trechos[0].texto_id == texto_esperado
    assert trechos[0].fontes
    assert trechos == sorted(trechos, key=lambda t: t.similaridade, reverse=True)


async def test_assunto_sem_relacao_nao_volta_nada(
    sessoes: async_sessionmaker[AsyncSession],
) -> None:
    await ingerir(BASE, EmbeddingsFalsos(), sessoes, MODELO)
    buscador = BuscadorConhecimento(EmbeddingsFalsos(), sessoes, limite=3, similaridade_minima=0.3)

    assert await buscador.buscar("receita de bolo de chocolate com cobertura") == []
