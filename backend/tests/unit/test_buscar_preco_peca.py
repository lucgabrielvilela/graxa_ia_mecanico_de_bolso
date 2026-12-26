from dataclasses import dataclass, field
from typing import Any, cast

from langchain_core.tools import BaseTool, StructuredTool

from app.domain.precos import Oferta, ResultadoPrecos
from app.services.precos import ErroBuscaWeb
from app.tools.buscar_preco_peca import (
    BUSCA_INDISPONIVEL,
    LIMITE_DO_DIA,
    MAX_NO_CHAT,
    criar_ferramenta,
    formatar,
)


def _oferta(preco: float, loja: str = "karhub.com.br") -> Oferta:
    return Oferta(titulo=f"Pastilha {preco}", url=f"https://{loja}/p/{preco}", preco=preco)


def _resultado(*ofertas: Oferta) -> ResultadoPrecos:
    return ResultadoPrecos(consulta="preço pastilha Uno 2012", ofertas=list(ofertas))


@dataclass
class BuscaFalsa:
    resultado: ResultadoPrecos = field(default_factory=_resultado)
    erro: Exception | None = None
    pedidos: list[tuple[str, str | None]] = field(default_factory=list)

    async def consultar(self, item: str, carro: str | None = None) -> ResultadoPrecos:
        self.pedidos.append((item, carro))
        if self.erro is not None:
            raise self.erro
        return self.resultado


async def _chamar(ferramenta: BaseTool, **argumentos: Any) -> Any:
    rotina = cast(StructuredTool, ferramenta).coroutine
    assert rotina is not None
    return await rotina(**argumentos)


def test_formatar_da_a_faixa_e_a_fonte_de_cada_preco() -> None:
    ofertas = [_oferta(32.86, "metropecas.com.br")] + [_oferta(60 + n) for n in range(5)]
    texto = formatar(_resultado(*ofertas))

    assert "de R$ 32,86 a R$ 64,00" in texto
    assert "Não invente preço" in texto
    assert "sem frete nem mão de obra" in texto
    assert (
        "- R$ 32,86 em metropecas.com.br: Pastilha 32.86 (https://metropecas.com.br/p/32.86)"
        in texto
    )
    assert texto.count("\n- ") == MAX_NO_CHAT


def test_formatar_preco_unico_e_sem_preco() -> None:
    assert "R$ 50,00. " in formatar(_resultado(_oferta(50)))
    vazio = formatar(_resultado())
    assert "Não achei preço confiável" in vazio
    assert "Não chute valores" in vazio


async def test_ferramenta_devolve_texto_e_artefato() -> None:
    busca = BuscaFalsa(resultado=_resultado(_oferta(30), _oferta(80, "loja.com.br")))
    ferramenta = criar_ferramenta(busca)

    texto, artefato = await _chamar(ferramenta, peca=" pastilha ", carro="  ")

    assert busca.pedidos == [("pastilha", None)]
    assert "de R$ 30,00 a R$ 80,00" in texto
    assert artefato == {
        "consulta": "preço pastilha Uno 2012",
        "minimo": 30,
        "maximo": 80,
        "ofertas": [
            {"loja": "karhub.com.br", "preco": 30, "url": "https://karhub.com.br/p/30"},
            {"loja": "loja.com.br", "preco": 80, "url": "https://loja.com.br/p/80"},
        ],
    }
    assert ferramenta.name == "buscar_preco_peca"


async def test_busca_fora_do_ar_nao_derruba_a_conversa() -> None:
    ferramenta = criar_ferramenta(BuscaFalsa(erro=ErroBuscaWeb("caiu")))

    assert await _chamar(ferramenta, peca="pastilha", carro="Uno") == (BUSCA_INDISPONIVEL, {})


async def test_limite_do_dia_nem_chama_a_busca() -> None:
    busca = BuscaFalsa()
    avisos = ["passou", None]

    async def limite() -> str | None:
        return avisos.pop(0)

    ferramenta = criar_ferramenta(busca, limite)

    assert await _chamar(ferramenta, peca="pastilha") == (LIMITE_DO_DIA, {})
    assert busca.pedidos == []
    await _chamar(ferramenta, peca="pastilha")
    assert busca.pedidos == [("pastilha", None)]
