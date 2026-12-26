"""Oficinas perto de um ponto ou de um lugar digitado (RF06), com cache no Postgres.

O ponto vai arredondado (~1 km) para o mapa e para o cache: buscas vizinhas reaproveitam
o mesmo resultado e a localização exata de ninguém fica guardada. A distância que a tela
mostra é recalculada a partir do ponto de verdade.
"""

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.domain.geo import Ponto, distancia_m
from app.domain.oficinas import Oficina, ResultadoOficinas
from app.domain.texto import normalizar
from app.repositories.cache import RepositorioCache
from app.services.mapa import ErroMapa, Lugar

# Onde fica uma cidade não muda: o lugar digitado fica guardado bem mais tempo
VALIDADE_DO_LUGAR = timedelta(days=90)


class Mapa(Protocol):
    async def procurar(self, texto: str) -> Lugar | None: ...
    async def nome_do_lugar(self, ponto: Ponto) -> str | None: ...
    async def oficinas_perto(self, centro: Ponto, raio_m: int) -> list[Oficina]: ...


def agora_utc() -> datetime:
    return datetime.now(UTC)


def _medir_de(ponto: Ponto, resultado: ResultadoOficinas) -> ResultadoOficinas:
    oficinas = [
        o.model_copy(update={"distancia_m": round(distancia_m(ponto, o.ponto))})
        for o in resultado.oficinas
    ]
    return resultado.model_copy(update={"oficinas": sorted(oficinas, key=lambda o: o.distancia_m)})


class BuscaDeOficinas:
    def __init__(
        self,
        mapa: Mapa,
        sessoes: async_sessionmaker[AsyncSession],
        settings: Settings,
        agora: Callable[[], datetime] = agora_utc,
    ) -> None:
        self._mapa = mapa
        self._sessoes = sessoes
        self._settings = settings
        self._agora = agora

    async def perto(self, ponto: Ponto) -> ResultadoOficinas:
        """As oficinas perto de um ponto (a localização do navegador). Levanta ErroMapa."""
        return _medir_de(ponto, await self._da_regiao(ponto.arredondado()))

    async def no_lugar(self, texto: str) -> ResultadoOficinas | None:
        """As oficinas perto de um lugar digitado ("Garanhuns"). None se o lugar não existe."""
        lugar = await self._lugar(texto)
        if lugar is None:
            return None
        resultado = await self._da_regiao(lugar.ponto.arredondado())
        return _medir_de(lugar.ponto, resultado.model_copy(update={"lugar": lugar.nome}))

    async def _lugar(self, texto: str) -> Lugar | None:
        # "Garanhuns, PE" e "garanhuns pe" são o mesmo lugar: sem acento, caixa nem pontuação
        chave = f"lugar:{' '.join(re.findall(r'\w+', normalizar(texto)))[:150]}"
        guardado = await self._ler(chave)
        if guardado is not None:
            return Lugar.model_validate(guardado)
        lugar = await self._mapa.procurar(texto)
        if lugar is not None:
            await self._guardar(chave, lugar.model_dump(mode="json"), VALIDADE_DO_LUGAR)
        return lugar

    async def _da_regiao(self, centro: Ponto) -> ResultadoOficinas:
        chave = f"oficinas:{centro.lat:.2f},{centro.lon:.2f}"
        guardado = await self._ler(chave)
        if guardado is not None:
            return ResultadoOficinas.model_validate(guardado)

        s = self._settings
        raio = s.oficinas_raio_m
        oficinas = await self._mapa.oficinas_perto(centro, raio)
        if len(oficinas) < s.oficinas_minimo and s.oficinas_raio_maximo_m > raio:
            # Cidade pequena: pouca oficina cadastrada perto, então olha a região toda
            raio = s.oficinas_raio_maximo_m
            oficinas = await self._mapa.oficinas_perto(centro, raio)
        try:
            lugar = await self._mapa.nome_do_lugar(centro)
        except ErroMapa:
            lugar = None  # sem o nome do bairro a lista continua útil
        resultado = ResultadoOficinas(
            lugar=lugar, centro=centro, raio_m=raio, oficinas=oficinas[: s.oficinas_resultados]
        )
        # Nada achado guarda só um dia: alguém pode cadastrar a oficina no mapa
        dias = s.oficinas_cache_dias if oficinas else 1
        await self._guardar(chave, resultado.model_dump(mode="json"), timedelta(days=dias))
        return resultado

    async def _ler(self, chave: str) -> object | None:
        async with self._sessoes() as sessao:
            return await RepositorioCache(sessao).ler(chave, self._agora())

    async def _guardar(self, chave: str, valor: object, validade: timedelta) -> None:
        async with self._sessoes.begin() as sessao:
            await RepositorioCache(sessao).guardar(chave, valor, self._agora(), validade)
