"""OpenStreetMap: o Nominatim diz onde fica um lugar e o Overpass acha as oficinas perto.

Regras de uso, que o projeto segue (Docs/ARQUITETURA.md, "custo zero"):
- Nominatim: no máximo 1 requisição por segundo, app identificado no User-Agent e cache.
- Overpass: uso justo. Se um servidor estiver cheio, tenta o próximo da lista.

O cache fica no serviço de oficinas (app/services/oficinas.py), não aqui.
"""

import asyncio
import logging
import time
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict

from app.core.config import Settings
from app.domain.geo import Ponto, distancia_m
from app.domain.oficinas import SEM_NOME, Oficina

logger = logging.getLogger(__name__)

# Identifica o app, como pede a política do Nominatim (sem e-mail de ninguém)
USER_AGENT = "Graxa.ia/0.1 (+https://github.com/lucgabrielvilela/graxa_ia_mecanico_de_bolso)"
# Quantos elementos o Overpass devolve no máximo: o suficiente para uma cidade inteira
MAX_ELEMENTOS = 80

# O que conta como oficina no OpenStreetMap, e como a tela chama cada uma
_TIPOS = {
    ("shop", "car_repair"): "oficina",
    ("craft", "car_repair"): "oficina",
    ("shop", "tyres"): "borracharia",
}


class ErroMapa(Exception):
    """O OpenStreetMap não respondeu, ou respondeu algo que não dá para usar."""


class Lugar(BaseModel):
    model_config = ConfigDict(frozen=True)

    nome: str
    ponto: Ponto


def _consulta_overpass(centro: Ponto, raio_m: int) -> str:
    perto = f"(around:{raio_m},{centro.lat},{centro.lon})"
    filtros = "".join(f'nwr["{chave}"="{valor}"]{perto};' for chave, valor in _TIPOS)
    return f"[out:json][timeout:20];({filtros});out center tags {MAX_ELEMENTOS};"


def _primeiro(valor: str | None) -> str | None:
    """No OpenStreetMap, vários telefones vêm separados por ponto e vírgula."""
    if not valor:
        return None
    return valor.split(";")[0].strip() or None


def _endereco(tags: dict[str, str]) -> str | None:
    rua = " ".join(p for p in (tags.get("addr:street"), tags.get("addr:housenumber")) if p)
    partes = [rua, tags.get("addr:suburb"), tags.get("addr:city")]
    texto = ", ".join(p for p in partes if p)
    return texto or None


def oficina_do_elemento(elemento: dict[str, Any], centro: Ponto) -> Oficina | None:
    """Um elemento do Overpass vira Oficina. Prédio e área vêm com o centro em `center`."""
    tags: dict[str, str] = elemento.get("tags") or {}
    coordenadas = elemento if "lat" in elemento else elemento.get("center")
    if not coordenadas or "lat" not in coordenadas:
        return None
    ponto = Ponto(lat=coordenadas["lat"], lon=coordenadas["lon"])
    tipo = next((nome for (k, v), nome in _TIPOS.items() if tags.get(k) == v), "oficina")
    return Oficina(
        id=f"{elemento['type']}/{elemento['id']}",
        nome=tags.get("name") or tags.get("brand") or SEM_NOME,
        ponto=ponto,
        distancia_m=round(distancia_m(centro, ponto)),
        endereco=_endereco(tags),
        telefone=_primeiro(
            tags.get("phone") or tags.get("contact:phone") or tags.get("contact:mobile")
        ),
        horario=tags.get("opening_hours"),
        tipo=tipo,
    )


def _nome_curto(endereco: dict[str, str]) -> str | None:
    # Só bairro e cidade: "neighbourhood" às vezes é nome de rua ou de condomínio
    bairro = endereco.get("suburb")
    cidade = endereco.get("city") or endereco.get("town") or endereco.get("village")
    partes = [p for p in (bairro, cidade) if p]
    return ", ".join(partes) or endereco.get("municipality") or endereco.get("state")


class ClienteMapa:
    def __init__(
        self, http: httpx.AsyncClient, settings: Settings, *, intervalo_nominatim_s: float = 1.0
    ) -> None:
        self._http = http
        self._nominatim = settings.nominatim_url.rstrip("/")
        self._overpass = settings.overpass_urls
        self._timeout = settings.mapa_timeout_s
        self._intervalo = intervalo_nominatim_s
        self._trava = asyncio.Lock()
        self._ultima = -float("inf")

    async def procurar(self, texto: str) -> Lugar | None:
        """Onde fica um lugar do Brasil ("Garanhuns", "Boa Viagem, Recife"). None se não achar."""
        dados = await self._chamar_nominatim(
            "/search",
            {"q": texto, "format": "jsonv2", "limit": 1, "countrycodes": "br", "addressdetails": 1},
        )
        if not isinstance(dados, list) or not dados:
            return None
        achado = dados[0]
        try:
            ponto = Ponto(lat=float(achado["lat"]), lon=float(achado["lon"]))
        except (KeyError, TypeError, ValueError) as erro:
            raise ErroMapa("Nominatim devolveu um lugar sem coordenadas") from erro
        nome = _nome_curto(achado.get("address") or {}) or str(achado.get("name") or texto)
        return Lugar(nome=nome, ponto=ponto)

    async def nome_do_lugar(self, ponto: Ponto) -> str | None:
        """Bairro e cidade de um ponto, para a tela dizer "perto de ..."."""
        dados = await self._chamar_nominatim(
            "/reverse", {"lat": ponto.lat, "lon": ponto.lon, "format": "jsonv2", "zoom": 14}
        )
        if not isinstance(dados, dict):
            return None
        return _nome_curto(dados.get("address") or {})

    async def oficinas_perto(self, centro: Ponto, raio_m: int) -> list[Oficina]:
        """As oficinas no raio, mais perto primeiro."""
        dados = await self._chamar_overpass(_consulta_overpass(centro, raio_m))
        elementos = dados.get("elements")
        if not isinstance(elementos, list):
            raise ErroMapa("Overpass respondeu sem a lista de elementos")
        oficinas = [o for e in elementos if (o := oficina_do_elemento(e, centro)) is not None]
        return sorted(oficinas, key=lambda o: o.distancia_m)

    async def _chamar_nominatim(self, caminho: str, params: dict[str, Any]) -> Any:
        async with self._trava:
            espera = self._ultima + self._intervalo - time.monotonic()
            if espera > 0:
                await asyncio.sleep(espera)
            try:
                resposta = await self._http.get(
                    f"{self._nominatim}{caminho}",
                    params=params,
                    headers={"User-Agent": USER_AGENT, "Accept-Language": "pt-BR"},
                    timeout=self._timeout,
                )
                resposta.raise_for_status()
                return resposta.json()
            except (httpx.HTTPError, ValueError) as erro:
                logger.warning("Nominatim falhou", extra={"erro": type(erro).__name__})
                raise ErroMapa("Nominatim indisponível") from erro
            finally:
                self._ultima = time.monotonic()

    async def _chamar_overpass(self, consulta: str) -> dict[str, Any]:
        for url in self._overpass:
            try:
                resposta = await self._http.post(
                    url,
                    data={"data": consulta},
                    headers={"User-Agent": USER_AGENT},
                    timeout=self._timeout,
                )
                resposta.raise_for_status()
                dados = resposta.json()
            except (httpx.HTTPError, ValueError) as erro:
                # Servidor cheio ou fora do ar: o próximo da lista pode estar livre
                logger.warning("Overpass falhou", extra={"url": url, "erro": type(erro).__name__})
                continue
            # Estourou o tempo lá dentro: vem 200, mas com o aviso e a lista vazia
            if isinstance(dados, dict) and "runtime error" not in str(dados.get("remark", "")):
                return dados
            logger.warning("Overpass não terminou a busca", extra={"url": url})
        raise ErroMapa("Nenhum servidor do Overpass respondeu")
