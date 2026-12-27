"""Orçamentos conferidos e a base de preço por cidade que sai deles."""

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.comparacao import chave_do_item, cidade_chave
from app.domain.orcamento import ItemOrcamento, TipoItem
from app.repositories.models import Budget, BudgetItem

# Uma oficina que manda 50 orçamentos não pode virar "o preço da cidade"
MAX_AMOSTRAS = 200


class RepositorioOrcamentos:
    def __init__(self, sessao: AsyncSession) -> None:
        self._sessao = sessao

    async def salvar(
        self,
        usuario_id: uuid.UUID,
        *,
        cidade: str,
        oficina: str | None,
        data: date | None,
        itens: list[ItemOrcamento],
    ) -> uuid.UUID:
        """Guarda o orçamento conferido. Os textos já chegam mascarados."""
        orcamento = Budget(
            user_id=usuario_id,
            city_key=cidade_chave(cidade),
            city=cidade,
            shop=oficina,
            budget_date=data,
            items=[
                BudgetItem(
                    description=item.descricao,
                    item_key=chave_do_item(item.descricao),
                    kind=item.tipo.value,
                    quantity=item.quantidade,
                    total=item.valor_total,
                    unit_price=round(item.valor_total / item.quantidade, 2),
                )
                for item in _com_valor(itens)
            ],
        )
        self._sessao.add(orcamento)
        await self._sessao.flush()
        return orcamento.id

    async def precos_na_cidade(self, cidade: str, chave: str, tipo: TipoItem) -> list[float]:
        """Preço unitário do mesmo item, do mesmo tipo, nos orçamentos da cidade."""
        consulta = (
            select(BudgetItem.unit_price)
            .join(Budget)
            .where(
                Budget.city_key == cidade_chave(cidade),
                BudgetItem.item_key == chave,
                BudgetItem.kind == tipo.value,
                BudgetItem.unit_price > 0,
            )
            .order_by(Budget.created_at.desc())
            .limit(MAX_AMOSTRAS)
        )
        return list((await self._sessao.scalars(consulta)).all())


def _com_valor(itens: list[ItemOrcamento]) -> list[ItemOrcamento]:
    """Item de valor zero (cortesia, "incluso") não diz nada sobre preço."""
    return [item for item in itens if item.valor_total > 0]
