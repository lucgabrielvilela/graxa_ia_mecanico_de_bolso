"""Cliente do Tavily com a rede simulada (httpx.MockTransport) e o filtro das páginas."""

import json
from collections.abc import Callable

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.services.precos import (
    ClienteTavily,
    ErroBuscaWeb,
    Pagina,
    montar_consulta,
    ofertas_das_paginas,
)

Responder = Callable[[httpx.Request], httpx.Response]
CHAVE = "tvly-de-teste"


def _cliente(settings: Settings, responder: Responder) -> tuple[ClienteTavily, list[httpx.Request]]:
    pedidos: list[httpx.Request] = []

    def transporte(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(pedido)
        return responder(pedido)

    http = httpx.AsyncClient(transport=httpx.MockTransport(transporte))
    com_chave = settings.model_copy(update={"tavily_api_key": SecretStr(CHAVE)})
    return ClienteTavily(http, com_chave), pedidos


def _pagina(url: str, titulo: str = "Pastilha de freio Uno", conteudo: str = "R$ 100,00") -> Pagina:
    return Pagina(titulo=titulo, url=url, conteudo=conteudo)


async def test_busca_no_brasil_com_a_chave_e_traduz_os_campos(settings: Settings) -> None:
    resultados = [
        {"title": "Pastilha", "url": "https://loja.com.br/1", "content": "R$ 98,45", "score": 0.6},
        {"title": None, "url": "https://loja.com.br/2", "content": "nada"},
        "lixo",
    ]
    cliente, pedidos = _cliente(
        settings, lambda _: httpx.Response(200, json={"results": resultados})
    )

    paginas = await cliente.buscar("preço pastilha uno")

    assert paginas == [
        Pagina(titulo="Pastilha", url="https://loja.com.br/1", conteudo="R$ 98,45"),
        Pagina(titulo="", url="https://loja.com.br/2", conteudo="nada"),
    ]
    (pedido,) = pedidos
    assert pedido.url == settings.tavily_url
    assert pedido.headers["Authorization"] == f"Bearer {CHAVE}"
    corpo = json.loads(pedido.content)
    assert corpo["query"] == "preço pastilha uno"
    assert corpo["country"] == "brazil"
    assert corpo["max_results"] == settings.precos_paginas
    assert corpo["include_answer"] is False


@pytest.mark.parametrize(
    "resposta",
    [
        httpx.Response(401, json={"detail": "chave inválida"}),
        httpx.Response(200, text="não é json"),
        httpx.Response(200, json=["lista"]),
        httpx.Response(200, json={"results": [{"title": "x", "url": None, "content": "y"}]}),
    ],
)
async def test_resposta_ruim_vira_erro_de_busca(
    settings: Settings, resposta: httpx.Response
) -> None:
    cliente, _ = _cliente(settings, lambda _: resposta)

    with pytest.raises(ErroBuscaWeb):
        await cliente.buscar("x")


async def test_rede_caida_vira_erro_de_busca(settings: Settings) -> None:
    def cair(pedido: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("demorou", request=pedido)

    cliente, _ = _cliente(settings, cair)

    with pytest.raises(ErroBuscaWeb):
        await cliente.buscar("x")


async def test_sem_chave_nem_tenta(settings: Settings) -> None:
    http = httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(500)))

    with pytest.raises(ErroBuscaWeb, match="TAVILY_API_KEY"):
        await ClienteTavily(http, settings).buscar("x")


def test_ofertas_uma_por_loja_so_da_peca_e_sem_site_de_governo() -> None:
    paginas = [
        _pagina("https://www.karhub.com.br/p/1", conteudo="De R$ 115,14 por R$ 98,45 ou R$ 103,63"),
        _pagina("https://karhub.com.br/p/2", conteudo="R$ 10,00"),  # mesma loja: fica a primeira
        _pagina(
            "https://maturo.com.br/x", titulo="  Pastilha   Cobreq\n Uno ", conteudo="R$ 67,03"
        ),
        _pagina("https://prefeitura.ma.gov.br/licitacao", conteudo="R$ 218,00"),
        _pagina("https://loja.com.br/tabela.PDF", conteudo="R$ 50,00"),
        _pagina("ftp://loja.com.br/x", conteudo="R$ 50,00"),
        _pagina(
            "https://combrek.com.br/x", titulo="Sapata Lona Freio Traseira", conteudo="R$ 94,45"
        ),
        _pagina("https://semprecos.com.br/x", conteudo="consulte"),
    ]

    ofertas = ofertas_das_paginas(paginas, "pastilha de freio dianteira")

    assert [(o.loja, o.preco, o.titulo) for o in ofertas] == [
        ("karhub.com.br", 103.63, "Pastilha de freio Uno"),
        ("maturo.com.br", 67.03, "Pastilha Cobreq Uno"),
    ]


def test_titulo_vazio_ganha_um_nome() -> None:
    (oferta,) = ofertas_das_paginas([_pagina("https://a.com.br/1", titulo="")], "kit")

    assert oferta.titulo == "Sem título"


def test_montar_consulta() -> None:
    assert montar_consulta(" pastilha  de freio ", "Uno 2012") == "preço pastilha de freio Uno 2012"
    assert montar_consulta("bateria", None) == "preço bateria"
