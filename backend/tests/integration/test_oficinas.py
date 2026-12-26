"""Oficinas perto no Postgres de verdade: cache, raio que abre em cidade pequena e a rota da API.

O OpenStreetMap é um mapa falso aqui: nada sai da máquina.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.oficinas import CREDITO, FALTA_O_LUGAR, LUGAR_NAO_ENCONTRADO, MAPA_FORA_DO_AR
from app.core.config import Settings
from app.domain.geo import Ponto
from app.domain.oficinas import Oficina
from app.main import create_app
from app.repositories.cache import RepositorioCache
from app.services.mapa import ErroMapa, Lugar
from app.services.oficinas import BuscaDeOficinas

GARANHUNS = Ponto(lat=-8.8906, lon=-36.4931)
AGORA = datetime(2026, 12, 26, 12, tzinfo=UTC)


def _oficina(n: int, lat: float) -> Oficina:
    ponto = Ponto(lat=lat, lon=GARANHUNS.lon)
    return Oficina(id=f"node/{n}", nome=f"Oficina {n}", ponto=ponto, distancia_m=0)


@dataclass
class MapaFalso:
    por_raio: dict[int, list[Oficina]] = field(default_factory=dict)
    lugares: dict[str, Lugar] = field(default_factory=dict)
    nome: str | None = "Boa Vista, Garanhuns"
    erro_no_nome: bool = False
    erro: bool = False
    chamadas: list[str] = field(default_factory=list)

    async def procurar(self, texto: str) -> Lugar | None:
        self.chamadas.append(f"procurar:{texto}")
        if self.erro:
            raise ErroMapa("caiu")
        return self.lugares.get(texto)

    async def nome_do_lugar(self, ponto: Ponto) -> str | None:
        self.chamadas.append("nome")
        if self.erro_no_nome:
            raise ErroMapa("caiu")
        return self.nome

    async def oficinas_perto(self, centro: Ponto, raio_m: int) -> list[Oficina]:
        self.chamadas.append(f"oficinas:{centro.lat},{centro.lon}:{raio_m}")
        if self.erro:
            raise ErroMapa("caiu")
        return self.por_raio.get(raio_m, [])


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


def _busca(
    sessoes: async_sessionmaker[AsyncSession],
    mapa: MapaFalso,
    url: str,
    agora: list[datetime] | None = None,
) -> BuscaDeOficinas:
    relogio = agora or [AGORA]
    return BuscaDeOficinas(mapa, sessoes, _settings(url), agora=lambda: relogio[0])


# ---------------------------------------------------------------- serviço


async def test_perto_guarda_no_cache_e_mede_do_ponto_de_verdade(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> None:
    mapa = MapaFalso(por_raio={5000: [_oficina(1, -8.90), _oficina(2, -8.88), _oficina(3, -8.95)]})
    busca = _busca(sessoes, mapa, migrated_database_url)

    primeira = await busca.perto(GARANHUNS)
    vizinho = Ponto(lat=-8.8899, lon=-36.4929)  # cai no mesmo quadrado de ~1 km
    segunda = await busca.perto(vizinho)

    assert mapa.chamadas == ["oficinas:-8.89,-36.49:5000", "nome"]  # o mapa só foi chamado uma vez
    assert primeira.lugar == "Boa Vista, Garanhuns"
    assert primeira.centro == Ponto(lat=-8.89, lon=-36.49)
    # A ordem e a distância vêm do ponto de verdade, não do quadrado arredondado
    assert [o.id for o in primeira.oficinas] == ["node/1", "node/2", "node/3"]
    assert primeira.oficinas[0].distancia_m == pytest.approx(1045, abs=5)
    assert segunda.oficinas[0].distancia_m != primeira.oficinas[0].distancia_m


async def test_cidade_pequena_abre_o_raio_e_corta_no_maximo_de_resultados(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> None:
    muitas = [_oficina(n, -8.89 - n / 1000) for n in range(15)]
    mapa = MapaFalso(por_raio={5000: [_oficina(99, -8.89)], 20000: muitas})
    busca = _busca(sessoes, mapa, migrated_database_url)

    resultado = await busca.perto(GARANHUNS)

    assert resultado.raio_m == 20000
    assert len(resultado.oficinas) == 10
    assert mapa.chamadas[:2] == ["oficinas:-8.89,-36.49:5000", "oficinas:-8.89,-36.49:20000"]


async def test_sem_nome_do_bairro_a_lista_continua(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> None:
    mapa = MapaFalso(por_raio={5000: [_oficina(1, -8.9)] * 3}, erro_no_nome=True)

    resultado = await _busca(sessoes, mapa, migrated_database_url).perto(GARANHUNS)

    assert resultado.lugar is None
    assert len(resultado.oficinas) == 3


async def test_nada_achado_fica_guardado_so_um_dia(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> None:
    mapa = MapaFalso()
    relogio = [AGORA]
    busca = _busca(sessoes, mapa, migrated_database_url, relogio)

    await busca.perto(GARANHUNS)
    await busca.perto(GARANHUNS)
    relogio[0] = AGORA + timedelta(days=1, minutes=1)
    await busca.perto(GARANHUNS)

    buscas = [c for c in mapa.chamadas if c.endswith(":5000")]
    assert len(buscas) == 2


async def test_no_lugar_guarda_o_lugar_e_usa_o_nome_digitado(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> None:
    mapa = MapaFalso(
        por_raio={5000: [_oficina(1, -8.9)] * 3},
        lugares={"Garanhuns": Lugar(nome="Garanhuns", ponto=GARANHUNS)},
    )
    busca = _busca(sessoes, mapa, migrated_database_url)

    resultado = await busca.no_lugar("Garanhuns")
    de_novo = await busca.no_lugar("  GARANHÚNS. ")  # o texto normalizado é a mesma chave

    assert resultado is not None
    assert resultado.lugar == "Garanhuns"
    assert de_novo == resultado
    assert mapa.chamadas.count("procurar:Garanhuns") == 1
    assert len(mapa.chamadas) == 3  # procurar, oficinas e nome: a segunda vez veio do cache


async def test_lugar_que_nao_existe_nao_busca_oficina(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> None:
    mapa = MapaFalso()

    assert await _busca(sessoes, mapa, migrated_database_url).no_lugar("Xyzlândia") is None
    assert mapa.chamadas == ["procurar:Xyzlândia"]


async def test_cache_vence_e_a_limpeza_apaga_o_vencido(
    sessoes: async_sessionmaker[AsyncSession],
) -> None:
    async with sessoes.begin() as sessao:
        cache = RepositorioCache(sessao)
        await cache.guardar("teste:a", {"x": 1}, AGORA, timedelta(hours=1))
        await cache.guardar("teste:a", {"x": 2}, AGORA, timedelta(hours=2))  # sobrescreve
        await cache.guardar("teste:b", [1], AGORA, timedelta(minutes=1))

    async with sessoes.begin() as sessao:
        cache = RepositorioCache(sessao)
        assert await cache.ler("teste:a", AGORA + timedelta(minutes=90)) == {"x": 2}
        assert await cache.ler("teste:b", AGORA + timedelta(minutes=2)) is None
        assert await cache.apagar_vencidos(AGORA + timedelta(minutes=2)) == 1
        assert await cache.ler("teste:b", AGORA) is None


# ---------------------------------------------------------------- rota


@pytest.fixture
async def montar(
    sessoes: async_sessionmaker[AsyncSession], migrated_database_url: str
) -> AsyncIterator[Any]:
    abertos: list[httpx.AsyncClient] = []

    async def fabrica(mapa: MapaFalso, **campos: Any) -> httpx.AsyncClient:
        settings = _settings(
            migrated_database_url,
            limite_contas_por_ip=10_000,
            limite_buscas_global=10_000,
            **campos,
        )
        app = create_app(settings, oficinas=BuscaDeOficinas(mapa, sessoes, settings))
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


async def test_rota_pela_localizacao_devolve_a_lista_com_o_credito(montar: Any) -> None:
    oficina = _oficina(1, -8.90).model_copy(update={"telefone": "87 3761-0000"})
    cliente = await montar(MapaFalso(por_raio={5000: [oficina] * 3}))
    login = await _entrar(cliente)

    resposta = await cliente.get(
        "/api/oficinas", params={"lat": -8.8906, "lon": -36.4931}, headers=login
    )

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["lugar"] == "Boa Vista, Garanhuns"
    assert corpo["raio_m"] == 5000
    assert corpo["credito"] == CREDITO
    primeira = corpo["oficinas"][0]
    assert primeira["nome"] == "Oficina 1"
    assert primeira["telefone"] == "87 3761-0000"
    assert primeira["distancia"] == "1,0 km"
    assert primeira["link"] == "https://www.openstreetmap.org/node/1"
    assert primeira["lat"] == -8.90


async def test_rota_pelo_lugar_digitado(montar: Any) -> None:
    mapa = MapaFalso(lugares={"Recife": Lugar(nome="Recife", ponto=Ponto(lat=-8.05, lon=-34.9))})
    cliente = await montar(mapa)

    resposta = await cliente.get(
        "/api/oficinas", params={"lugar": "Recife"}, headers=await _entrar(cliente)
    )

    assert resposta.status_code == 200
    assert resposta.json()["lugar"] == "Recife"
    assert resposta.json()["oficinas"] == []


@pytest.mark.parametrize(
    ("params", "status", "mensagem"),
    [
        ({}, 422, FALTA_O_LUGAR),
        ({"lat": -8.9}, 422, FALTA_O_LUGAR),
        ({"lugar": "   "}, 422, FALTA_O_LUGAR),
        ({"lugar": "Xyzlândia"}, 404, LUGAR_NAO_ENCONTRADO),
    ],
)
async def test_rota_sem_lugar_ou_lugar_que_nao_existe(
    montar: Any, params: dict[str, Any], status: int, mensagem: str
) -> None:
    cliente = await montar(MapaFalso())

    resposta = await cliente.get("/api/oficinas", params=params, headers=await _entrar(cliente))

    assert resposta.status_code == status
    assert resposta.json()["detail"] == mensagem


async def test_rota_com_coordenada_invalida_e_422(montar: Any) -> None:
    cliente = await montar(MapaFalso())

    resposta = await cliente.get(
        "/api/oficinas", params={"lat": 200, "lon": 0}, headers=await _entrar(cliente)
    )

    assert resposta.status_code == 422


async def test_rota_com_mapa_fora_do_ar_e_503(montar: Any) -> None:
    cliente = await montar(MapaFalso(erro=True))

    resposta = await cliente.get(
        "/api/oficinas", params={"lugar": "Recife"}, headers=await _entrar(cliente)
    )

    assert resposta.status_code == 503
    assert resposta.json()["detail"] == MAPA_FORA_DO_AR


async def test_rota_pede_login(montar: Any) -> None:
    cliente = await montar(MapaFalso())

    assert (await cliente.get("/api/oficinas", params={"lugar": "Recife"})).status_code == 401


async def test_rota_tem_limite_de_buscas_por_conta(montar: Any) -> None:
    mapa = MapaFalso(lugares={"Recife": Lugar(nome="Recife", ponto=Ponto(lat=-8.05, lon=-34.9))})
    cliente = await montar(mapa, limite_buscas_por_conta=2)
    login = await _entrar(cliente)

    codigos = [
        (await cliente.get("/api/oficinas", params={"lugar": "Recife"}, headers=login)).status_code
        for _ in range(3)
    ]

    assert codigos == [200, 200, 429]
