"""Cliente do OpenStreetMap com a rede simulada (httpx.MockTransport): nada sai da máquina."""

import json
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest

from app.core.config import Settings
from app.domain.geo import Ponto
from app.domain.oficinas import SEM_NOME
from app.services.mapa import USER_AGENT, ClienteMapa, ErroMapa, oficina_do_elemento

CENTRO = Ponto(lat=-8.89, lon=-36.49)
Responder = Callable[[httpx.Request], httpx.Response]


def _cliente(
    settings: Settings, responder: Responder, *, intervalo: float = 0
) -> tuple[ClienteMapa, list[httpx.Request]]:
    pedidos: list[httpx.Request] = []

    def transporte(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(pedido)
        return responder(pedido)

    http = httpx.AsyncClient(transport=httpx.MockTransport(transporte))
    return ClienteMapa(http, settings, intervalo_nominatim_s=intervalo), pedidos


def _json(dados: Any, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json=dados)


# ---------------------------------------------------------------- Nominatim


async def test_procurar_acha_o_lugar_no_brasil_e_se_identifica(settings: Settings) -> None:
    achado = [{"lat": "-8.89", "lon": "-36.49", "address": {"city": "Garanhuns"}}]
    mapa, pedidos = _cliente(settings, lambda _: _json(achado))

    lugar = await mapa.procurar("garanhuns")

    assert lugar is not None
    assert lugar.nome == "Garanhuns"
    assert lugar.ponto == CENTRO
    [pedido] = pedidos
    assert pedido.url.path == "/search"
    assert pedido.url.params["countrycodes"] == "br"
    assert pedido.headers["User-Agent"] == USER_AGENT


async def test_procurar_sem_endereco_usa_o_nome_do_lugar_ou_o_texto(settings: Settings) -> None:
    respostas = iter([[{"lat": "1", "lon": "2", "name": "Serra"}], [{"lat": "1", "lon": "2"}]])
    mapa, _ = _cliente(settings, lambda _: _json(next(respostas)))

    assert (await mapa.procurar("x")).nome == "Serra"  # type: ignore[union-attr]
    assert (await mapa.procurar("Taquaritinga")).nome == "Taquaritinga"  # type: ignore[union-attr]


async def test_procurar_lugar_que_nao_existe_devolve_none(settings: Settings) -> None:
    mapa, _ = _cliente(settings, lambda _: _json([]))

    assert await mapa.procurar("cidade que não existe") is None


async def test_procurar_com_lugar_sem_coordenadas_e_erro(settings: Settings) -> None:
    mapa, _ = _cliente(settings, lambda _: _json([{"name": "sem lat"}]))

    with pytest.raises(ErroMapa):
        await mapa.procurar("x")


@pytest.mark.parametrize(
    "resposta",
    [
        httpx.Response(503),
        httpx.Response(200, text="isso não é json"),
    ],
)
async def test_nominatim_fora_do_ar_vira_erro_do_mapa(
    settings: Settings, resposta: httpx.Response
) -> None:
    mapa, _ = _cliente(settings, lambda _: resposta)

    with pytest.raises(ErroMapa):
        await mapa.procurar("x")


async def test_nome_do_lugar_diz_bairro_e_cidade(settings: Settings) -> None:
    respostas = iter(
        [
            {"address": {"suburb": "Boa Vista", "town": "Garanhuns", "road": "Rua X"}},
            {"address": {"state": "Pernambuco"}},
            {"address": {}},
            [],
        ]
    )
    mapa, pedidos = _cliente(settings, lambda _: _json(next(respostas)))

    assert await mapa.nome_do_lugar(CENTRO) == "Boa Vista, Garanhuns"
    assert await mapa.nome_do_lugar(CENTRO) == "Pernambuco"
    assert await mapa.nome_do_lugar(CENTRO) is None
    assert await mapa.nome_do_lugar(CENTRO) is None
    assert pedidos[0].url.path == "/reverse"


async def test_nominatim_respeita_uma_chamada_por_vez_com_intervalo(settings: Settings) -> None:
    mapa, _ = _cliente(settings, lambda _: _json([]), intervalo=0.2)

    inicio = time.monotonic()
    await mapa.procurar("a")
    await mapa.procurar("b")

    assert time.monotonic() - inicio >= 0.2


# ---------------------------------------------------------------- Overpass


def _elementos(*elementos: dict[str, Any]) -> httpx.Response:
    return _json({"elements": list(elementos)})


NO = {
    "type": "node",
    "id": 1,
    "lat": -8.891,
    "lon": -36.49,
    "tags": {
        "shop": "car_repair",
        "name": "Oficina do Zé",
        "addr:street": "Rua A",
        "addr:housenumber": "10",
        "addr:city": "Garanhuns",
        "phone": "+55 87 99999-0000; +55 87 3761-0000",
        "opening_hours": "Mo-Fr 08:00-18:00",
    },
}
PREDIO = {
    "type": "way",
    "id": 2,
    "center": {"lat": -8.95, "lon": -36.49},
    "tags": {"shop": "tyres"},
}


async def test_oficinas_perto_le_no_e_predio_e_ordena_pela_distancia(settings: Settings) -> None:
    mapa, pedidos = _cliente(settings, lambda _: _elementos(PREDIO, NO))

    oficinas = await mapa.oficinas_perto(CENTRO, 5000)

    assert [o.id for o in oficinas] == ["node/1", "way/2"]
    ze, borracharia = oficinas
    assert ze.nome == "Oficina do Zé"
    assert ze.endereco == "Rua A 10, Garanhuns"
    assert ze.telefone == "+55 87 99999-0000"
    assert ze.horario == "Mo-Fr 08:00-18:00"
    assert ze.link == "https://www.openstreetmap.org/node/1"
    assert borracharia.tipo == "borracharia"
    assert borracharia.nome == SEM_NOME
    assert borracharia.endereco is None
    consulta = parse_qs(pedidos[0].content.decode())["data"][0]
    assert "around:5000,-8.89,-36.49" in consulta
    assert '"craft"="car_repair"' in consulta


def test_elemento_sem_coordenada_e_descartado() -> None:
    assert oficina_do_elemento({"type": "relation", "id": 3, "tags": {}}, CENTRO) is None
    assert oficina_do_elemento({"type": "way", "id": 4, "center": {}}, CENTRO) is None


def test_telefone_vazio_e_marca_no_lugar_do_nome() -> None:
    elemento = {
        "type": "node",
        "id": 5,
        "lat": 0,
        "lon": 0,
        "tags": {"craft": "car_repair", "brand": "Bosch Car Service", "phone": " ; "},
    }

    oficina = oficina_do_elemento(elemento, CENTRO)

    assert oficina is not None
    assert oficina.nome == "Bosch Car Service"
    assert oficina.telefone is None


async def test_overpass_cheio_tenta_o_proximo_servidor(settings: Settings) -> None:
    def responder(pedido: httpx.Request) -> httpx.Response:
        if pedido.url.host == "overpass-api.de":
            return httpx.Response(429)
        return _elementos(NO)

    mapa, pedidos = _cliente(settings, responder)

    oficinas = await mapa.oficinas_perto(CENTRO, 5000)

    assert len(oficinas) == 1
    assert len(pedidos) == 2


async def test_overpass_que_estoura_o_tempo_la_dentro_conta_como_falha(settings: Settings) -> None:
    respostas = iter(
        [
            _json({"elements": [], "remark": "runtime error: Query timed out"}),
            httpx.Response(200, content=json.dumps(["não é objeto"]).encode()),
        ]
    )
    mapa, _ = _cliente(settings, lambda _: next(respostas))

    with pytest.raises(ErroMapa):
        await mapa.oficinas_perto(CENTRO, 5000)


async def test_overpass_sem_lista_de_elementos_e_erro(settings: Settings) -> None:
    mapa, _ = _cliente(settings, lambda _: _json({"remark": "ok"}))

    with pytest.raises(ErroMapa):
        await mapa.oficinas_perto(CENTRO, 5000)


async def test_todos_os_servidores_fora_do_ar_e_erro(settings: Settings) -> None:
    def cair(pedido: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem rede", request=pedido)

    mapa, pedidos = _cliente(settings, cair)

    with pytest.raises(ErroMapa):
        await mapa.oficinas_perto(CENTRO, 5000)
    assert len(pedidos) == len(settings.overpass_urls)
