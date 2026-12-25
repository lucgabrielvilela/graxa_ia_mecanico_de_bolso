"""Modelos do domínio, validados pelo Pydantic.

As saídas do LLM viram estes objetos: nada de texto solto.
"""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.domain.risco import NivelRisco
from app.domain.texto import normalizar

ANO_MINIMO = 1950
ANO_MAXIMO = 2100
MAX_CAUSAS = 3
# Demo aberta: limita quantos carros cada conta anônima guarda
MAX_CARROS_POR_USUARIO = 5

NomeCurto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
TextoExplicativo = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)
]


class _Imutavel(BaseModel):
    model_config = ConfigDict(frozen=True)


class Carro(_Imutavel):
    """Carro do usuário (RF01)."""

    marca: NomeCurto
    modelo: NomeCurto
    ano: int = Field(ge=ANO_MINIMO, le=ANO_MAXIMO)
    km: int | None = Field(default=None, ge=0)

    @property
    def descricao(self) -> str:
        return f"{self.marca} {self.modelo} {self.ano}"

    def mesmo_carro(self, outro: "Carro") -> bool:
        """Mesma marca, modelo e ano, sem ligar para maiúscula, acento ou espaço."""
        return self._chave == outro._chave

    @property
    def _chave(self) -> tuple[str, str, int]:
        return normalizar(self.marca), normalizar(self.modelo), self.ano


class Confianca(StrEnum):
    BAIXA = "baixa"
    MEDIA = "media"
    ALTA = "alta"


class CausaProvavel(_Imutavel):
    """Uma causa provável, explicada para quem não entende de carro (RF03)."""

    nome: NomeCurto
    explicacao: TextoExplicativo
    confianca: Confianca
    o_que_o_mecanico_verifica: TextoExplicativo


class Diagnostico(_Imutavel):
    """Resultado do diagnóstico: de 1 a 3 causas, o risco e sempre o mecânico (RF03, RF04)."""

    causas: list[CausaProvavel] = Field(min_length=1, max_length=MAX_CAUSAS)
    nivel_risco: NivelRisco
    # RNF01: nunca existe diagnóstico que dispense o mecânico
    recomenda_mecanico: Literal[True] = True
