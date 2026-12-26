"""Preço de peça e de serviço (RF07): busca na web pelo Tavily, com cache no Postgres.

O Tavily devolve páginas de loja; daqui sai um preço por página (o menor à vista) e a
faixa. O plano grátis tem poucas buscas por mês: a mesma pergunta fica guardada 7 dias
e cada conta tem limite por dia (app/services/limites.py).

Do texto das páginas só sai o número: o título, a loja e o link vão para o agente, o
resto não (texto de site é dado de fora e pode tentar dar ordem ao LLM).
"""

import logging
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from statistics import median
from typing import Protocol
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.domain.precos import (
    Oferta,
    ResultadoPrecos,
    fala_de,
    palavra_principal,
    precos_no_texto,
    sem_fora_da_curva,
)
from app.domain.texto import normalizar
from app.repositories.cache import RepositorioCache

logger = logging.getLogger(__name__)

MAX_TITULO = 120
# Licitação de prefeitura e PDF de tabela não são preço de balcão
_HOST_FORA = (".gov.br", ".jus.br", ".leg.br", ".mil.br")


class ErroBuscaWeb(Exception):
    """A busca na web não respondeu, ou está desligada (sem TAVILY_API_KEY)."""


class Pagina(BaseModel):
    model_config = ConfigDict(frozen=True)

    titulo: str
    url: str
    conteudo: str


class _RespostaTavily(BaseModel):
    results: list[Pagina]


class BuscaWeb(Protocol):
    async def buscar(self, consulta: str) -> list[Pagina]: ...


def agora_utc() -> datetime:
    return datetime.now(UTC)


class ClienteTavily:
    def __init__(self, http: httpx.AsyncClient, settings: Settings) -> None:
        self._http = http
        self._settings = settings

    async def buscar(self, consulta: str) -> list[Pagina]:
        s = self._settings
        if s.tavily_api_key is None:
            raise ErroBuscaWeb("TAVILY_API_KEY não configurada")
        corpo = {
            "query": consulta,
            "search_depth": "basic",
            "max_results": s.precos_paginas,
            "country": "brazil",
            "include_answer": False,
        }
        cabecalhos = {"Authorization": f"Bearer {s.tavily_api_key.get_secret_value()}"}
        try:
            resposta = await self._http.post(
                s.tavily_url, json=corpo, headers=cabecalhos, timeout=s.precos_timeout_s
            )
            resposta.raise_for_status()
            # O Tavily manda title e content; aqui viram titulo e conteudo
            dados = resposta.json()
            paginas = [
                {"titulo": p.get("title") or "", "url": p.get("url"), "conteudo": p.get("content")}
                for p in dados.get("results", [])
                if isinstance(p, dict)
            ]
            return _RespostaTavily.model_validate({"results": paginas}).results
        except (httpx.HTTPError, ValueError, ValidationError, AttributeError) as erro:
            raise ErroBuscaWeb(type(erro).__name__) from erro


def _serve(pagina: Pagina) -> bool:
    partes = urlsplit(pagina.url)
    host = partes.netloc.lower()
    return (
        partes.scheme in {"http", "https"}
        and bool(host)
        and not host.endswith(_HOST_FORA)
        and not partes.path.lower().endswith(".pdf")
    )


def ofertas_das_paginas(paginas: list[Pagina], item: str) -> list[Oferta]:
    """Um preço por loja, só de página que fala da peça: a mediana dos preços à vista.

    A mediana segura os dois tipos de página: na de produto, fica entre o preço cheio e
    o do Pix; no artigo com vários valores, fica no meio em vez de pegar o menor número.
    """
    palavra = palavra_principal(item)
    ofertas: dict[str, Oferta] = {}
    for pagina in filter(_serve, paginas):
        precos = precos_no_texto(pagina.conteudo)
        if not precos or not fala_de(pagina.titulo, palavra):
            continue
        titulo = " ".join(pagina.titulo.split())[:MAX_TITULO] or "Sem título"
        oferta = Oferta(titulo=titulo, url=pagina.url, preco=round(median(precos), 2))
        ofertas.setdefault(oferta.loja, oferta)
    return sem_fora_da_curva(list(ofertas.values()))


def montar_consulta(item: str, carro: str | None) -> str:
    return " ".join(f"preço {item} {carro or ''}".split())


class BuscaDePrecos:
    def __init__(
        self,
        web: BuscaWeb,
        sessoes: async_sessionmaker[AsyncSession],
        settings: Settings,
        agora: Callable[[], datetime] = agora_utc,
    ) -> None:
        self._web = web
        self._sessoes = sessoes
        self._settings = settings
        self._agora = agora

    async def consultar(self, item: str, carro: str | None = None) -> ResultadoPrecos:
        """As ofertas achadas na web, mais barata primeiro. Levanta ErroBuscaWeb."""
        consulta = montar_consulta(item, carro)
        # "Pastilha de freio, Uno!" e "pastilha de freio uno" são a mesma pergunta
        chave = f"precos:{' '.join(re.findall(r'\w+', normalizar(consulta)))[:150]}"
        async with self._sessoes() as sessao:
            guardado = await RepositorioCache(sessao).ler(chave, self._agora())
        if guardado is not None:
            return ResultadoPrecos.model_validate(guardado)

        ofertas = ofertas_das_paginas(await self._web.buscar(consulta), item)
        s = self._settings
        resultado = ResultadoPrecos(
            consulta=consulta,
            ofertas=sorted(ofertas, key=lambda o: o.preco)[: s.precos_resultados],
        )
        # Sem preço achado guarda só um dia: pode ser a busca que veio ruim
        dias = s.precos_cache_dias if ofertas else 1
        async with self._sessoes.begin() as sessao:
            await RepositorioCache(sessao).guardar(
                chave, resultado.model_dump(mode="json"), self._agora(), timedelta(days=dias)
            )
        return resultado
