"""Conferência do orçamento (RF09 + RF10): guarda o que o usuário confirmou e compara cada item.

Para cada linha:
1. a faixa da cidade, se outros orçamentos conferidos já trazem o mesmo item;
2. se a cidade ainda tem pouco e for peça, o preço de loja na internet (no máximo
   MAX_BUSCAS_NA_WEB por orçamento, para não gastar a cota do Tavily);
3. senão, "sem base". Mão de obra só se compara com a cidade.

A comparação é feita antes de salvar: o orçamento não entra na própria referência.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import date

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.comparacao import (
    Fonte,
    Referencia,
    Veredito,
    chave_do_item,
    comparar,
    faixa_da_cidade,
)
from app.domain.dados_pessoais import mascarar
from app.domain.orcamento import MAX_ITENS, ItemOrcamento, TipoItem
from app.repositories.orcamentos import RepositorioOrcamentos
from app.services.precos import ErroBuscaWeb
from app.tools.buscar_preco_peca import Busca

logger = logging.getLogger(__name__)

MAX_BUSCAS_NA_WEB = 3
AVISO = (
    "Comparação de referência, não é laudo: oficina, marca da peça e garantia mudam o preço. "
    "Converse com a oficina antes de decidir."
)


class OrcamentoConfirmado(BaseModel):
    """O orçamento depois que o usuário conferiu e corrigiu a leitura."""

    model_config = ConfigDict(str_strip_whitespace=True)

    cidade: str = Field(min_length=2, max_length=80)
    oficina: str | None = Field(default=None, max_length=120)
    data: date | None = None
    carro: str | None = Field(default=None, max_length=80)
    itens: list[ItemOrcamento] = Field(min_length=1, max_length=MAX_ITENS)


class ItemConferido(BaseModel):
    descricao: str
    tipo: TipoItem
    quantidade: float
    valor_total: float
    valor_unitario: float
    veredito: Veredito
    referencia: Referencia | None


class Conferencia(BaseModel):
    id: uuid.UUID
    cidade: str
    itens: list[ItemConferido]
    acima: int
    aviso: str = AVISO


def _web(minimo: float | None, maximo: float | None, amostras: int) -> Referencia | None:
    if minimo is None or maximo is None:
        return None
    return Referencia(fonte=Fonte.INTERNET, minimo=minimo, maximo=maximo, amostras=amostras)


class ConferenciaDeOrcamento:
    def __init__(
        self,
        sessoes: async_sessionmaker[AsyncSession],
        precos: Busca | None,
        limite_da_web: Callable[[], Awaitable[str | None]] | None = None,
    ) -> None:
        self._sessoes = sessoes
        self._precos = precos
        self._limite_da_web = limite_da_web

    async def conferir(self, usuario_id: uuid.UUID, orcamento: OrcamentoConfirmado) -> Conferencia:
        cidade = mascarar(orcamento.cidade)
        # Mascara de novo: o usuário pode ter digitado dado pessoal ao corrigir a leitura
        itens = [item.mascarado() for item in orcamento.itens]
        oficina = mascarar(orcamento.oficina) if orcamento.oficina else None
        async with self._sessoes() as sessao:
            repositorio = RepositorioOrcamentos(sessao)
            referencias = [await self._da_cidade(repositorio, cidade, item) for item in itens]
        referencias = await self._completar_com_a_web(itens, referencias, orcamento.carro)
        conferidos = [
            ItemConferido(
                descricao=item.descricao,
                tipo=item.tipo,
                quantidade=item.quantidade,
                valor_total=item.valor_total,
                valor_unitario=(unitario := round(item.valor_total / item.quantidade, 2)),
                veredito=comparar(unitario, referencia),
                referencia=referencia,
            )
            for item, referencia in zip(itens, referencias, strict=True)
        ]
        async with self._sessoes.begin() as sessao:
            identificador = await RepositorioOrcamentos(sessao).salvar(
                usuario_id, cidade=cidade, oficina=oficina, data=orcamento.data, itens=itens
            )
        return Conferencia(
            id=identificador,
            cidade=cidade,
            itens=conferidos,
            acima=sum(1 for c in conferidos if c.veredito is Veredito.ACIMA),
        )

    @staticmethod
    async def _da_cidade(
        repositorio: RepositorioOrcamentos, cidade: str, item: ItemOrcamento
    ) -> Referencia | None:
        chave = chave_do_item(item.descricao)
        if chave is None:
            return None
        return faixa_da_cidade(await repositorio.precos_na_cidade(cidade, chave, item.tipo))

    async def _completar_com_a_web(
        self,
        itens: list[ItemOrcamento],
        referencias: list[Referencia | None],
        carro: str | None,
    ) -> list[Referencia | None]:
        completas = list(referencias)
        if self._precos is None:
            return completas
        buscas = 0
        for indice, (item, referencia) in enumerate(zip(itens, referencias, strict=True)):
            if referencia is not None or item.tipo is not TipoItem.PECA:
                continue
            if buscas == MAX_BUSCAS_NA_WEB:
                break
            if self._limite_da_web is not None and await self._limite_da_web() is not None:
                break
            buscas += 1
            try:
                achado = await self._precos.consultar(item.descricao, carro)
            except ErroBuscaWeb as erro:
                logger.warning("Preço na web falhou na conferência", extra={"erro": str(erro)})
                break
            completas[indice] = _web(achado.minimo, achado.maximo, len(achado.ofertas))
        return completas
