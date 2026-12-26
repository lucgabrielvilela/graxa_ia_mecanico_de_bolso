"""A avaliação no Postgres de verdade: monta o agente da produção e não deixa rastro."""

from typing import Any

from langchain_core.messages import AIMessage
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.repositories.models import Car, User
from app.services.llm import ServicoLLM
from tests.evals.casos import Caso
from tests.evals.conversa import Oficina
from tests.support.llm_falso import ModeloRoteirizado

CASO = Caso.model_validate(
    {
        "id": "bolo",
        "tipo": "conversa",
        "mensagem": "me passa uma receita de bolo",
        "carro": {"marca": "Fiat", "modelo": "Uno", "ano": 2012},
        "respostas": [],
    }
)


class BuscaVazia:
    async def buscar(self, consulta: str) -> list[Any]:
        return []


async def test_cada_caso_usa_uma_conta_nova_e_apaga_no_fim(migrated_database_url: str) -> None:
    engine = create_async_engine(migrated_database_url)
    sessoes = async_sessionmaker(engine, expire_on_commit=False)
    modelo = ModeloRoteirizado(roteiro=[AIMessage("Eu só entendo de carro!"), ValueError("bug")])
    oficina = Oficina(
        Settings(database_url=migrated_database_url, environment="test"),
        sessoes,
        ServicoLLM([modelo], tentativas=0),
        BuscaVazia(),
    )

    async def contar() -> tuple[int | None, int | None]:
        async with sessoes() as sessao:
            contas = await sessao.scalar(select(func.count()).select_from(User))
            return contas, await sessao.scalar(select(func.count()).select_from(Car))

    try:
        antes = await contar()
        certo = await oficina.rodar(CASO)
        quebrado = await oficina.rodar(CASO)
        assert await contar() == antes
    finally:
        await engine.dispose()

    assert certo.texto == "Eu só entendo de carro!"
    assert "Fiat Uno 2012" in modelo.chamadas[0][0].text  # o carro do caso chegou ao agente
    assert quebrado.erro is not None
