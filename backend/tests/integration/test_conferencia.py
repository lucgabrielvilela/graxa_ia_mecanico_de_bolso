"""Conferência do orçamento no Postgres de verdade: base da cidade, web falsa, rota e ferramenta."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.domain.comparacao import Fonte, Veredito
from app.domain.orcamento import ItemOrcamento, TipoItem
from app.domain.precos import Oferta, ResultadoPrecos
from app.main import create_app
from app.repositories.contas import RepositorioContas
from app.repositories.models import Budget, BudgetItem
from app.repositories.orcamentos import RepositorioOrcamentos
from app.services.conferencia import (
    MAX_BUSCAS_NA_WEB,
    ConferenciaDeOrcamento,
    OrcamentoConfirmado,
)
from app.services.precos import ErroBuscaWeb
from app.tools import precos_locais


@dataclass
class PrecosFalsos:
    ofertas: list[float] = field(default_factory=lambda: [150.0, 180.0, 200.0])
    erro: bool = False
    consultas: list[tuple[str, str | None]] = field(default_factory=list)

    async def consultar(self, item: str, carro: str | None = None) -> ResultadoPrecos:
        self.consultas.append((item, carro))
        if self.erro:
            raise ErroBuscaWeb("caiu")
        return ResultadoPrecos(
            consulta=item,
            ofertas=[
                Oferta(titulo=item, url=f"https://loja{n}.com.br/p", preco=p)
                for n, p in enumerate(self.ofertas)
            ],
        )


def _item(
    descricao: str, valor: float, tipo: TipoItem = TipoItem.PECA, qtd: float = 1
) -> ItemOrcamento:
    return ItemOrcamento(descricao=descricao, tipo=tipo, quantidade=qtd, valor_total=valor)


def _cidade() -> str:
    """Cidade nova a cada teste: o banco é o mesmo para todos."""
    return f"Cidade {uuid.uuid4().hex[:8]}/PE"


@pytest.fixture
async def sessoes(migrated_database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(migrated_database_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def _usuario(sessoes: async_sessionmaker[AsyncSession]) -> uuid.UUID:
    async with sessoes.begin() as sessao:
        usuario, _ = await RepositorioContas(sessao).criar()
    return usuario


async def _semear(
    sessoes: async_sessionmaker[AsyncSession], cidade: str, item: ItemOrcamento, vezes: int = 3
) -> None:
    usuario = await _usuario(sessoes)
    for _ in range(vezes):
        async with sessoes.begin() as sessao:
            await RepositorioOrcamentos(sessao).salvar(
                usuario, cidade=cidade, oficina=None, data=None, itens=[item]
            )


# ---------------------------------------------------------------- repositório


async def test_base_da_cidade_junta_o_mesmo_item_escrito_diferente(
    sessoes: async_sessionmaker[AsyncSession],
) -> None:
    cidade = _cidade()
    usuario = await _usuario(sessoes)
    async with sessoes.begin() as sessao:
        await RepositorioOrcamentos(sessao).salvar(
            usuario,
            cidade=cidade,
            oficina="Oficina X",
            data=None,
            itens=[
                _item("Jogo pastilha freio Cobreq", 180),
                _item("Disco de freio", 330, qtd=2),
                _item("Pastilha freio", 120, tipo=TipoItem.MAO_DE_OBRA),
                _item("Brinde", 0),
            ],
        )

    async with sessoes() as sessao:
        repo = RepositorioOrcamentos(sessao)
        pastilha = await repo.precos_na_cidade(
            cidade.split("/")[0], "pastilha freio", TipoItem.PECA
        )
        disco = await repo.precos_na_cidade(cidade, "disco freio", TipoItem.PECA)
        outra = await repo.precos_na_cidade("Outra", "pastilha freio", TipoItem.PECA)
        itens = await sessao.scalar(
            select(func.count())
            .select_from(BudgetItem)
            .join(Budget)
            .where(Budget.user_id == usuario)
        )

    assert pastilha == [180.0]
    assert disco == [165.0]  # preço unitário
    assert outra == []
    assert itens == 3  # o brinde de R$ 0 não entra


async def test_apagar_a_conta_apaga_os_orcamentos(
    sessoes: async_sessionmaker[AsyncSession],
) -> None:
    cidade = _cidade()
    usuario = await _usuario(sessoes)
    async with sessoes.begin() as sessao:
        await RepositorioOrcamentos(sessao).salvar(
            usuario, cidade=cidade, oficina=None, data=None, itens=[_item("Pastilha freio", 100)]
        )
    async with sessoes.begin() as sessao:
        await RepositorioContas(sessao).apagar(usuario)

    async with sessoes() as sessao:
        sobrou = await sessao.scalar(
            select(func.count()).select_from(Budget).where(Budget.user_id == usuario)
        )
    assert sobrou == 0


# ---------------------------------------------------------------- serviço


async def test_compara_com_a_cidade_e_completa_com_a_web(
    sessoes: async_sessionmaker[AsyncSession],
) -> None:
    cidade = _cidade()
    for valor in (100.0, 110.0, 120.0):
        await _semear(sessoes, cidade, _item("Pastilha freio", valor), vezes=1)
    web = PrecosFalsos()
    conferencia = ConferenciaDeOrcamento(sessoes, web)

    resultado = await conferencia.conferir(
        await _usuario(sessoes),
        OrcamentoConfirmado(
            cidade=cidade,
            carro="Uno 2012",
            oficina="Oficina tel (87) 99812-3307",
            itens=[
                _item("Jogo pastilha de freio", 189.9),
                _item("Disco de freio", 330, qtd=2),
                _item("Mão de obra", 180, tipo=TipoItem.MAO_DE_OBRA),
                _item("Revisão placa PEX4F21", 90, tipo=TipoItem.OUTRO),
            ],
        ),
    )

    pastilha, disco, mao, revisao = resultado.itens
    assert pastilha.veredito is Veredito.ACIMA
    assert pastilha.referencia is not None
    assert pastilha.referencia.fonte is Fonte.CIDADE
    assert disco.valor_unitario == 165.0
    assert disco.veredito is Veredito.DENTRO
    assert disco.referencia is not None
    assert disco.referencia.fonte is Fonte.INTERNET
    assert mao.veredito is Veredito.SEM_BASE
    assert revisao.descricao == "Revisão placa [placa]"
    assert resultado.acima == 1
    assert web.consultas == [("Disco de freio", "Uno 2012")]
    async with sessoes() as sessao:
        salvo = await sessao.get(Budget, resultado.id)
    assert salvo is not None
    assert salvo.shop == "Oficina tel [telefone]"


async def test_web_tem_teto_por_orcamento_e_respeita_o_limite(
    sessoes: async_sessionmaker[AsyncSession],
) -> None:
    usuario = await _usuario(sessoes)
    itens = [_item(f"Peça número {n} especial", 100) for n in range(MAX_BUSCAS_NA_WEB + 2)]
    web = PrecosFalsos()

    await ConferenciaDeOrcamento(sessoes, web).conferir(
        usuario, OrcamentoConfirmado(cidade=_cidade(), itens=itens)
    )
    assert len(web.consultas) == MAX_BUSCAS_NA_WEB

    async def estourou() -> str:
        return "chega"

    bloqueada = PrecosFalsos()
    await ConferenciaDeOrcamento(sessoes, bloqueada, estourou).conferir(
        usuario, OrcamentoConfirmado(cidade=_cidade(), itens=itens)
    )
    assert bloqueada.consultas == []


async def test_web_fora_do_ar_ou_sem_oferta_fica_sem_base(
    sessoes: async_sessionmaker[AsyncSession],
) -> None:
    usuario = await _usuario(sessoes)
    pedido = OrcamentoConfirmado(cidade=_cidade(), itens=[_item("Correia dentada", 200)])

    caiu = await ConferenciaDeOrcamento(sessoes, PrecosFalsos(erro=True)).conferir(usuario, pedido)
    vazia = await ConferenciaDeOrcamento(sessoes, PrecosFalsos(ofertas=[])).conferir(
        usuario, pedido
    )
    sem_web = await ConferenciaDeOrcamento(sessoes, None).conferir(usuario, pedido)

    assert caiu.itens[0].veredito is Veredito.SEM_BASE
    assert vazia.itens[0].veredito is Veredito.SEM_BASE
    assert sem_web.itens[0].veredito is Veredito.SEM_BASE


# ---------------------------------------------------------------- ferramenta


async def test_precos_locais(sessoes: async_sessionmaker[AsyncSession]) -> None:
    cidade = _cidade()
    for valor in (100.0, 120.0, 140.0):
        await _semear(
            sessoes, cidade, _item("Troca de óleo", valor, tipo=TipoItem.MAO_DE_OBRA), vezes=1
        )
    ferramenta = precos_locais.criar_ferramenta(sessoes)

    async def chamar(**args: Any) -> tuple[str, Any]:
        mensagem = await ferramenta.ainvoke(
            {"type": "tool_call", "id": "1", "name": ferramenta.name, "args": args}
        )
        return str(mensagem.content), mensagem.artifact

    achou, artefato = await chamar(item="troca de óleo", cidade=cidade, mao_de_obra=True)
    peca, _ = await chamar(item="troca de óleo", cidade=cidade)
    generico, _ = await chamar(item="kit", cidade=cidade)

    assert "R$ 110,00 a R$ 130,00" in achou
    assert "mediana de R$ 120,00" in achou
    assert artefato["amostras"] == 3
    assert "Ainda não há orçamentos" in peca
    assert "Ainda não há orçamentos" in generico


# ---------------------------------------------------------------- rota


async def test_rota_confere_e_tem_limite(migrated_database_url: str) -> None:
    settings = Settings(
        database_url=migrated_database_url,
        environment="test",
        limite_contas_por_ip=10_000,
        limite_leituras_por_conta=1,
        limite_leituras_global=10_000,
    )
    app = create_app(settings, precos=PrecosFalsos())  # type: ignore[arg-type]
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://t"
    ) as cliente:
        token = (await cliente.post("/api/sessao")).json()["token"]
        cabecalho = {"Authorization": f"Bearer {token}"}
        corpo = {
            "cidade": _cidade(),
            "data": "2026-12-14",
            "itens": [
                {"descricao": "Disco de freio", "tipo": "peca", "valor_total": 330, "quantidade": 2}
            ],
        }

        primeira = await cliente.post("/api/orcamentos", json=corpo, headers=cabecalho)
        segunda = await cliente.post("/api/orcamentos", json=corpo, headers=cabecalho)
        vazio = await cliente.post("/api/orcamentos", json=corpo | {"itens": []}, headers=cabecalho)
    await app.state.engine.dispose()

    assert primeira.status_code == 201, primeira.text
    item = primeira.json()["itens"][0]
    assert item["veredito"] == "dentro"
    assert item["referencia"]["fonte"] == "internet"
    assert "não é laudo" in primeira.json()["aviso"]
    assert segunda.status_code == 429
    assert vazio.status_code == 422
