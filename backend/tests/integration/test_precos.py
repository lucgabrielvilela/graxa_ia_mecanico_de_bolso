"""Preço de peça no Postgres de verdade: cache, limite e a rota da API.

O Tavily é uma busca falsa aqui: nada sai da máquina.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.precos import AVISO, BUSCA_FORA_DO_AR
from app.core.config import Settings
from app.main import create_app
from app.repositories.cache import RepositorioCache
from app.services.limites import LIMITE_GLOBAL_DE_PRECOS, Limites
from app.services.precos import BuscaDePrecos, ErroBuscaWeb, Pagina

AGORA = datetime(2026, 12, 26, 12, tzinfo=UTC)


def _paginas(*precos: str) -> list[Pagina]:
    return [
        Pagina(titulo=f"Pastilha de freio {n}", url=f"https://loja{n}.com.br/p", conteudo=preco)
        for n, preco in enumerate(precos)
    ]


@dataclass
class WebFalsa:
    paginas: list[Pagina] = field(default_factory=list)
    erro: bool = False
    consultas: list[str] = field(default_factory=list)

    async def buscar(self, consulta: str) -> list[Pagina]:
        self.consultas.append(consulta)
        if self.erro:
            raise ErroBuscaWeb("caiu")
        return self.paginas


@pytest.fixture
async def sessoes(migrated_database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(migrated_database_url)
    fabrica = async_sessionmaker(engine, expire_on_commit=False)
    async with fabrica.begin() as sessao:
        await RepositorioCache(sessao).apagar_vencidos(datetime(9999, 1, 1, tzinfo=UTC))
    yield fabrica
    await engine.dispose()


def _settings(url: str, **campos: Any) -> Settings:
    padrao: dict[str, Any] = {"database_url": url, "environment": "test"}
    return Settings(**(padrao | campos))


# ---------------------------------------------------------------- serviço


async def test_consulta_guarda_no_cache_e_ordena_do_mais_barato(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> None:
    web = WebFalsa(_paginas("R$ 103,63", "R$ 67,03", "R$ 80,00"))
    settings = _settings(migrated_database_url, precos_resultados=2)
    busca = BuscaDePrecos(web, sessoes, settings, agora=lambda: AGORA)

    primeira = await busca.consultar("Pastilha de freio", "Uno 2012")
    segunda = await busca.consultar("pastilha de freio!", "uno 2012")

    assert web.consultas == ["preço Pastilha de freio Uno 2012"]  # a web só foi chamada uma vez
    assert [o.preco for o in primeira.ofertas] == [67.03, 80.0]
    assert segunda == primeira


async def test_nada_achado_fica_guardado_so_um_dia(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> None:
    web = WebFalsa(_paginas("consulte o preço"))
    relogio = [AGORA]
    busca = BuscaDePrecos(web, sessoes, _settings(migrated_database_url), agora=lambda: relogio[0])

    assert (await busca.consultar("pastilha")).ofertas == []
    relogio[0] = AGORA + timedelta(hours=23)
    await busca.consultar("pastilha")
    relogio[0] = AGORA + timedelta(days=1, minutes=1)
    await busca.consultar("pastilha")

    assert len(web.consultas) == 2


# ---------------------------------------------------------------- rota


@pytest.fixture
async def montar(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> AsyncIterator[Any]:
    abertos: list[httpx.AsyncClient] = []

    async def fabrica(web: WebFalsa, **campos: Any) -> httpx.AsyncClient:
        settings = _settings(
            migrated_database_url,
            limite_contas_por_ip=10_000,
            limite_precos_global=10_000,
            **campos,
        )
        app = create_app(settings, precos=BuscaDePrecos(web, sessoes, settings))
        cliente = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://teste")
        cliente.app = app  # type: ignore[attr-defined]
        abertos.append(cliente)
        return cliente

    yield fabrica
    for cliente in abertos:
        await cliente.aclose()
        await cliente.app.state.engine.dispose()  # type: ignore[attr-defined]


async def _entrar(cliente: httpx.AsyncClient) -> dict[str, str]:
    resposta = await cliente.post("/api/sessao")
    assert resposta.status_code == 201, resposta.text
    return {"Authorization": f"Bearer {resposta.json()['token']}"}


async def test_rota_devolve_a_faixa_as_lojas_e_o_aviso(montar: Any) -> None:
    web = WebFalsa(_paginas("R$ 103,63", "R$ 67,03"))
    cliente = await montar(web)

    resposta = await cliente.get(
        "/api/precos",
        params={"item": "  pastilha de freio ", "carro": "Uno 2012"},
        headers=await _entrar(cliente),
    )

    assert resposta.status_code == 200, resposta.text
    assert web.consultas == ["preço pastilha de freio Uno 2012"]
    assert resposta.json() == {
        "consulta": "preço pastilha de freio Uno 2012",
        "minimo": 67.03,
        "maximo": 103.63,
        "ofertas": [
            {
                "titulo": "Pastilha de freio 1",
                "loja": "loja1.com.br",
                "url": "https://loja1.com.br/p",
                "preco": 67.03,
            },
            {
                "titulo": "Pastilha de freio 0",
                "loja": "loja0.com.br",
                "url": "https://loja0.com.br/p",
                "preco": 103.63,
            },
        ],
        "aviso": AVISO,
    }


async def test_rota_sem_carro_e_com_carro_vazio(montar: Any) -> None:
    web = WebFalsa()
    cliente = await montar(web)
    login = await _entrar(cliente)

    for params in ({"item": "bateria"}, {"item": "bateria", "carro": "   "}):
        resposta = await cliente.get("/api/precos", params=params, headers=login)
        assert resposta.status_code == 200, resposta.text
        assert resposta.json()["minimo"] is None

    assert web.consultas == ["preço bateria"]  # a segunda veio do cache


@pytest.mark.parametrize("params", [{}, {"item": " a "}, {"item": "x" * 101}])
async def test_rota_com_item_invalido_e_422(montar: Any, params: dict[str, str]) -> None:
    cliente = await montar(WebFalsa())

    resposta = await cliente.get("/api/precos", params=params, headers=await _entrar(cliente))

    assert resposta.status_code == 422


async def test_rota_com_busca_fora_do_ar_e_503(montar: Any) -> None:
    cliente = await montar(WebFalsa(erro=True))

    resposta = await cliente.get(
        "/api/precos", params={"item": "pastilha"}, headers=await _entrar(cliente)
    )

    assert resposta.status_code == 503
    assert resposta.json()["detail"] == BUSCA_FORA_DO_AR


async def test_rota_pede_login(montar: Any) -> None:
    cliente = await montar(WebFalsa())

    assert (await cliente.get("/api/precos", params={"item": "pastilha"})).status_code == 401


async def test_rota_tem_limite_por_conta(montar: Any) -> None:
    web = WebFalsa()
    cliente = await montar(web, limite_precos_por_conta=2)
    login = await _entrar(cliente)

    codigos = [
        (await cliente.get("/api/precos", params={"item": "pastilha"}, headers=login)).status_code
        for _ in range(3)
    ]

    assert codigos == [200, 200, 429]


async def test_limite_global_do_agente(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> None:
    # Um dia só deste teste: as rotas acima também contam no teto global de hoje
    settings = _settings(migrated_database_url, limite_precos_global=1)
    limites = Limites(sessoes, settings, hoje=lambda: date(2001, 1, 1))

    primeira = await limites.preco_global()
    segunda = await limites.preco_global()

    assert primeira is None
    assert segunda == LIMITE_GLOBAL_DE_PRECOS
