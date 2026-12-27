"""Orçamento de oficina lido de uma foto (RF08): itens, valores, oficina, cidade e data.

O schema é o contrato com o LLM de visão: o que não couber aqui é recusado. Antes de
sair daqui para qualquer lugar, todo texto passa pelo mascaramento (RNF05).
"""

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.dados_pessoais import mascarar

MAX_ITENS = 30
VALOR_MAXIMO = 1_000_000


class TipoItem(StrEnum):
    PECA = "peca"
    MAO_DE_OBRA = "mao_de_obra"
    OUTRO = "outro"


class ItemOrcamento(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    descricao: str = Field(
        min_length=2, max_length=120, description="O item como está escrito no orçamento"
    )
    tipo: TipoItem = Field(description="peca, mao_de_obra (serviço) ou outro")
    quantidade: float = Field(default=1, gt=0, le=1000)
    valor_total: float = Field(
        ge=0, le=VALOR_MAXIMO, description="Valor da linha em reais (quantidade vezes unitário)"
    )

    def mascarado(self) -> "ItemOrcamento":
        return self.model_copy(update={"descricao": mascarar(self.descricao)})


class OrcamentoLido(BaseModel):
    """O que o leitor achou na foto. Campos que não deu para ler ficam vazios."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    e_orcamento: bool = Field(
        description="A foto é mesmo um orçamento, nota ou recibo de oficina ou de autopeças?"
    )
    itens: list[ItemOrcamento] = Field(default=[], max_length=MAX_ITENS)
    total: float | None = Field(default=None, ge=0, le=VALOR_MAXIMO)
    oficina: str | None = Field(default=None, max_length=120)
    cidade: str | None = Field(default=None, max_length=80)
    data: date | None = None

    @field_validator("data", mode="before")
    @classmethod
    def _data_ou_nada(cls, valor: object) -> object:
        """Data num formato estranho vira vazio: não derruba a leitura do resto."""
        if not isinstance(valor, str):
            return valor
        for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y"):
            try:
                return datetime.strptime(valor.strip(), formato).date()
            except ValueError:
                continue
        return None

    def mascarado(self) -> "OrcamentoLido":
        return self.model_copy(
            update={
                "itens": [i.mascarado() for i in self.itens],
                "oficina": mascarar(self.oficina) if self.oficina else None,
                "cidade": mascarar(self.cidade) if self.cidade else None,
            }
        )

    @property
    def soma_dos_itens(self) -> float:
        return round(sum(i.valor_total for i in self.itens), 2)
