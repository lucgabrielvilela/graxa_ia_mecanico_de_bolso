"""Memória do carro no Postgres de verdade: carros, histórico e isolamento entre usuários."""

import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.domain.models import (
    MAX_CARROS_POR_USUARIO,
    Carro,
    CausaProvavel,
    Confianca,
    Diagnostico,
)
from app.domain.risco import NivelRisco
from app.repositories.carros import CarroNaoEncontrado
from app.repositories.models import Diagnosis, User
from app.services.memoria_do_carro import SEM_CARRO, MemoriaDoCarro, Situacao
from app.tools.config import config_da_conversa
from app.tools.salvar_carro import criar_ferramenta

UNO = Carro(marca="Fiat", modelo="Uno", ano=2010, km=120_000)


@pytest.fixture
async def sessoes(migrated_database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(migrated_database_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
def memoria(sessoes: async_sessionmaker[AsyncSession]) -> MemoriaDoCarro:
    return MemoriaDoCarro(sessoes)


async def _novo_usuario(sessoes: async_sessionmaker[AsyncSession]) -> uuid.UUID:
    async with sessoes.begin() as sessao:
        usuario = User()
        sessao.add(usuario)
    return usuario.id


@pytest.fixture
async def usuario(sessoes: async_sessionmaker[AsyncSession]) -> uuid.UUID:
    return await _novo_usuario(sessoes)


def _diagnostico(
    nome: str = "Pastilha gasta", risco: NivelRisco = NivelRisco.CUIDADO
) -> Diagnostico:
    causa = CausaProvavel(
        nome=nome,
        explicacao="A pastilha aperta o disco para o carro parar.",
        confianca=Confianca.MEDIA,
        o_que_o_mecanico_verifica="A espessura das pastilhas.",
    )
    return Diagnostico(causas=[causa], nivel_risco=risco)


# ---------------------------------------------------------------- carros (RF01)


async def test_salva_carro_novo(memoria: MemoriaDoCarro, usuario: uuid.UUID) -> None:
    resultado = await memoria.salvar_carro(usuario, UNO)

    assert resultado.situacao is Situacao.NOVO
    assert resultado.carro is not None
    assert [c.carro for c in await memoria.carros(usuario)] == [UNO]


async def test_mesmo_carro_nao_duplica(memoria: MemoriaDoCarro, usuario: uuid.UUID) -> None:
    primeiro = await memoria.salvar_carro(usuario, UNO)

    sem_km = await memoria.salvar_carro(usuario, Carro(marca="fiat", modelo="UNO", ano=2010))
    mesma_km = await memoria.salvar_carro(usuario, UNO)

    assert sem_km.situacao is mesma_km.situacao is Situacao.IGUAL
    assert sem_km.carro == mesma_km.carro == primeiro.carro
    assert len(await memoria.carros(usuario)) == 1


async def test_km_nova_atualiza_o_carro(memoria: MemoriaDoCarro, usuario: uuid.UUID) -> None:
    primeiro = await memoria.salvar_carro(usuario, UNO)

    resultado = await memoria.salvar_carro(usuario, UNO.model_copy(update={"km": 125_000}))

    assert resultado.situacao is Situacao.ATUALIZADO
    assert resultado.carro is not None
    assert primeiro.carro is not None
    assert resultado.carro.id == primeiro.carro.id
    assert [c.carro.km for c in await memoria.carros(usuario)] == [125_000]


async def test_limite_de_carros_por_usuario(memoria: MemoriaDoCarro, usuario: uuid.UUID) -> None:
    for ano in range(2000, 2000 + MAX_CARROS_POR_USUARIO):
        await memoria.salvar_carro(usuario, UNO.model_copy(update={"ano": ano}))

    resultado = await memoria.salvar_carro(usuario, Carro(marca="VW", modelo="Gol", ano=2015))
    repetido = await memoria.salvar_carro(usuario, UNO.model_copy(update={"ano": 2000}))

    assert resultado.situacao is Situacao.LIMITE
    assert resultado.carro is None
    assert repetido.situacao is Situacao.IGUAL
    assert len(await memoria.carros(usuario)) == MAX_CARROS_POR_USUARIO


async def test_cada_usuario_ve_so_os_seus_carros(
    memoria: MemoriaDoCarro, sessoes: async_sessionmaker[AsyncSession], usuario: uuid.UUID
) -> None:
    outro = await _novo_usuario(sessoes)
    await memoria.salvar_carro(usuario, UNO)

    resultado = await memoria.salvar_carro(outro, UNO)

    assert resultado.situacao is Situacao.NOVO
    assert len(await memoria.carros(usuario)) == len(await memoria.carros(outro)) == 1


async def test_ferramenta_grava_no_banco(memoria: MemoriaDoCarro, usuario: uuid.UUID) -> None:
    ferramenta = criar_ferramenta(memoria)
    chamada = {
        "name": "salvar_carro",
        "args": {"marca": "Fiat", "modelo": "Uno", "ano": 2010, "km": 120_000},
        "id": "1",
        "type": "tool_call",
    }

    mensagem = await ferramenta.ainvoke(chamada, config=config_da_conversa(usuario))

    assert mensagem.artifact["situacao"] == "novo"
    assert [c.carro for c in await memoria.carros(usuario)] == [UNO]


# ---------------------------------------------------------------- histórico (RF05)


async def test_historico_do_mais_novo_para_o_mais_antigo(
    memoria: MemoriaDoCarro, usuario: uuid.UUID
) -> None:
    uno = (await memoria.salvar_carro(usuario, UNO)).carro
    gol = (await memoria.salvar_carro(usuario, Carro(marca="VW", modelo="Gol", ano=2015))).carro
    assert uno is not None
    assert gol is not None

    await memoria.registrar_diagnostico(usuario, uno.id, "barulho ao frear", _diagnostico())
    await memoria.registrar_diagnostico(
        usuario, gol.id, "luz do óleo acesa", _diagnostico("Óleo baixo", NivelRisco.PARE), "conv-2"
    )

    historico = await memoria.historico(usuario)
    so_do_uno = await memoria.historico(usuario, carro_id=uno.id)

    assert [d.sintoma for d in historico] == ["luz do óleo acesa", "barulho ao frear"]
    assert historico[0].carro == "VW Gol 2015"
    assert historico[0].risco is NivelRisco.PARE
    assert historico[0].causas[0].nome == "Óleo baixo"
    assert historico[0].conversa_id == "conv-2"
    assert [d.sintoma for d in so_do_uno] == ["barulho ao frear"]
    assert len(await memoria.historico(usuario, limite=1)) == 1


async def test_nao_grava_diagnostico_no_carro_de_outro(
    memoria: MemoriaDoCarro, sessoes: async_sessionmaker[AsyncSession], usuario: uuid.UUID
) -> None:
    carro = (await memoria.salvar_carro(usuario, UNO)).carro
    assert carro is not None
    intruso = await _novo_usuario(sessoes)

    with pytest.raises(CarroNaoEncontrado):
        await memoria.registrar_diagnostico(intruso, carro.id, "teste", _diagnostico())

    assert await memoria.historico(intruso) == []
    assert await memoria.historico(intruso, carro_id=carro.id) == []


async def test_contexto_traz_carros_e_ultimos_diagnosticos(
    memoria: MemoriaDoCarro, usuario: uuid.UUID
) -> None:
    assert await memoria.contexto(usuario) == SEM_CARRO

    carro = (await memoria.salvar_carro(usuario, UNO)).carro
    assert carro is not None
    for numero in range(5):
        await memoria.registrar_diagnostico(usuario, carro.id, f"sintoma {numero}", _diagnostico())

    contexto = await memoria.contexto(usuario)

    assert "- Fiat Uno 2010, 120.000 km" in contexto
    assert [f"sintoma {n}" in contexto for n in range(5)] == [False, False, True, True, True]


async def test_apagar_usuario_apaga_carros_e_historico(
    memoria: MemoriaDoCarro, sessoes: async_sessionmaker[AsyncSession], usuario: uuid.UUID
) -> None:
    carro = (await memoria.salvar_carro(usuario, UNO)).carro
    assert carro is not None
    await memoria.registrar_diagnostico(usuario, carro.id, "barulho", _diagnostico())

    async with sessoes.begin() as sessao:
        await sessao.execute(text("DELETE FROM users WHERE id = :id"), {"id": usuario})

    async with sessoes() as sessao:
        restantes = await sessao.scalar(
            select(func.count()).select_from(Diagnosis).where(Diagnosis.car_id == carro.id)
        )
    assert restantes == 0


async def test_banco_recusa_risco_invalido(
    memoria: MemoriaDoCarro, sessoes: async_sessionmaker[AsyncSession], usuario: uuid.UUID
) -> None:
    carro = (await memoria.salvar_carro(usuario, UNO)).carro
    assert carro is not None

    with pytest.raises(IntegrityError):
        async with sessoes.begin() as sessao:
            sessao.add(Diagnosis(car_id=carro.id, symptom="x", risk="tranquilo", causes=[]))
