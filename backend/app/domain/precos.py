"""Preço de peça e de serviço achado na web: as ofertas, a faixa e de onde veio cada valor.

As páginas de loja trazem vários números: preço cheio, preço no Pix, parcela, frete.
Daqui sai um valor por página (a mediana dos preços à vista) e a faixa entre as páginas.
"""

import re
from statistics import median
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

from app.domain.texto import normalizar

# R$ 1.234,56 / R$ 98,45 / R$98 (vírgula com centavos opcional)
_PRECO = re.compile(r"R\$\s?(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{2}))?")
# "6x de R$ 17,27", "10 x R$ 9,90": é parcela, não o preço
_PARCELA = re.compile(r"\d{1,2}\s?x\s?(?:de\s)?$", re.IGNORECASE)
# Abaixo disso é frete grátis, cupom ou R$ 0,00 de produto esgotado
PRECO_MINIMO = 5.0
PRECO_MAXIMO = 100_000.0
# Um valor 4 vezes acima ou abaixo da mediana é outro produto (kit, peça errada, parcela)
FATOR_FORA_DA_CURVA = 4
MINIMO_PARA_FILTRAR = 3
# Palavras que não dizem qual é a peça: "troca de embreagem" é sobre a embreagem
_GENERICAS = frozenset({"troca", "preco", "valor", "servico", "conserto", "peca", "kit", "jogo"})
TAMANHO_MINIMO_DA_PALAVRA = 4


class Oferta(BaseModel):
    model_config = ConfigDict(frozen=True)

    titulo: str
    url: str
    preco: float = Field(gt=0)

    @property
    def loja(self) -> str:
        """O site sem o "www.", que é o que a pessoa reconhece ("karhub.com.br")."""
        return urlsplit(self.url).netloc.lower().removeprefix("www.")


class ResultadoPrecos(BaseModel):
    consulta: str
    ofertas: list[Oferta]

    @property
    def minimo(self) -> float | None:
        return min((o.preco for o in self.ofertas), default=None)

    @property
    def maximo(self) -> float | None:
        return max((o.preco for o in self.ofertas), default=None)


def reais(valor: float) -> str:
    """98.45 -> "R$ 98,45"; 1234.5 -> "R$ 1.234,50"."""
    inteiro, centavos = f"{valor:,.2f}".split(".")
    return f"R$ {inteiro.replace(',', '.')},{centavos}"


def precos_no_texto(texto: str) -> list[float]:
    """Os preços à vista que aparecem num texto, sem parcelas e sem valores absurdos."""
    valores = []
    for achado in _PRECO.finditer(texto):
        if _PARCELA.search(texto[max(0, achado.start() - 12) : achado.start()]):
            continue
        inteiro, centavos = achado.groups()
        valor = int(inteiro.replace(".", "")) + int(centavos or 0) / 100
        if PRECO_MINIMO <= valor <= PRECO_MAXIMO:
            valores.append(valor)
    return valores


def palavra_principal(item: str) -> str | None:
    """A palavra que diz qual é a peça: a primeira que não é genérica ("embreagem")."""
    palavras: list[str] = re.findall(r"\w+", normalizar(item))
    for palavra in palavras:
        if len(palavra) >= TAMANHO_MINIMO_DA_PALAVRA and palavra not in _GENERICAS:
            return palavra
    return None


def fala_de(titulo: str, palavra: str | None) -> bool:
    """O título é da peça pedida? Sem palavra principal ("kit"), aceita qualquer um."""
    return palavra is None or palavra in normalizar(titulo)


def sem_fora_da_curva(ofertas: list[Oferta]) -> list[Oferta]:
    """Tira o que é claramente outro produto (um kit de 4 no meio de peças avulsas)."""
    if len(ofertas) < MINIMO_PARA_FILTRAR:
        return ofertas
    meio = median(o.preco for o in ofertas)
    return [
        o for o in ofertas if meio / FATOR_FORA_DA_CURVA <= o.preco <= meio * FATOR_FORA_DA_CURVA
    ]
