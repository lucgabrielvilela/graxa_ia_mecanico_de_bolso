"""Ferramenta precos_locais: quanto as oficinas da cidade cobram por um item (RF10).

A base sai dos orçamentos que os usuários conferiram no app. Com poucas amostras a
ferramenta diz que não há base, e o agente parte para buscar_preco_peca.
"""

from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.comparacao import chave_do_item, faixa_da_cidade, mediana
from app.domain.orcamento import TipoItem
from app.domain.precos import reais
from app.repositories.orcamentos import RepositorioOrcamentos

NOME = "precos_locais"
DESCRICAO = (
    "Consulta quanto as oficinas de uma cidade cobram por uma peça ou um serviço, a partir "
    "de orçamentos que outros usuários do app conferiram. Use antes de buscar_preco_peca "
    "quando souber a cidade do usuário, e para dizer se um orçamento está caro na cidade dele."
)
SEM_BASE = (
    "Ainda não há orçamentos suficientes de '{item}' em {cidade} para comparar. Use "
    "buscar_preco_peca se for peça; se for mão de obra, diga que varia de oficina para "
    "oficina e sugira pedir mais de um orçamento."
)
_COMO_USAR = (
    "Diga que é a faixa do meio de orçamentos que pessoas da cidade conferiram no app, "
    "não uma tabela oficial, e que marca da peça e garantia mudam o preço."
)


class EntradaPrecosLocais(BaseModel):
    item: str = Field(min_length=2, max_length=100, description="A peça ou o serviço")
    cidade: str = Field(min_length=2, max_length=80, description="A cidade do usuário")
    mao_de_obra: bool = Field(
        default=False, description="true se for o serviço (mão de obra), false se for a peça"
    )


def criar_ferramenta(sessoes: async_sessionmaker[AsyncSession]) -> BaseTool:
    async def precos_locais(
        item: str, cidade: str, mao_de_obra: bool = False
    ) -> tuple[str, dict[str, Any]]:
        sem_base: tuple[str, dict[str, Any]] = (SEM_BASE.format(item=item, cidade=cidade), {})
        chave = chave_do_item(item)
        if chave is None:
            return sem_base
        tipo = TipoItem.MAO_DE_OBRA if mao_de_obra else TipoItem.PECA
        async with sessoes() as sessao:
            valores = await RepositorioOrcamentos(sessao).precos_na_cidade(cidade, chave, tipo)
        faixa = faixa_da_cidade(valores)
        if faixa is None:
            return sem_base
        texto = (
            f"Em {cidade}, '{item}' ({'mão de obra' if mao_de_obra else 'peça'}) costuma sair "
            f"de {reais(faixa.minimo)} a {reais(faixa.maximo)}, mediana de "
            f"{reais(mediana(valores))}, em {faixa.amostras} orçamentos. " + _COMO_USAR
        )
        return texto, faixa.model_dump(mode="json") | {"mediana": mediana(valores)}

    return StructuredTool.from_function(
        coroutine=precos_locais,
        name=NOME,
        description=DESCRICAO,
        args_schema=EntradaPrecosLocais,
        response_format="content_and_artifact",
    )
