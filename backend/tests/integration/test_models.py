from collections.abc import AsyncIterator

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.repositories.models import Car, User


@pytest.fixture
async def session(migrated_database_url: str) -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(migrated_database_url)
    async with AsyncSession(engine, expire_on_commit=False) as sessao:
        yield sessao
    await engine.dispose()


def _carro(**campos: object) -> Car:
    padrao: dict[str, object] = {"brand": "Fiat", "model": "Uno", "year": 2010, "km": 120_000}
    return Car(**(padrao | campos))


async def test_salva_usuario_com_carro(session: AsyncSession) -> None:
    usuario = User(cars=[_carro()])
    session.add(usuario)
    await session.commit()

    carro = await session.scalar(select(Car).where(Car.user_id == usuario.id))

    assert carro is not None
    assert (carro.brand, carro.model, carro.year) == ("Fiat", "Uno", 2010)
    assert carro.created_at is not None


async def test_apagar_usuario_apaga_os_carros(session: AsyncSession) -> None:
    usuario = User(cars=[_carro(), _carro(model="Palio")])
    session.add(usuario)
    await session.commit()

    await session.delete(usuario)
    await session.commit()

    restantes = await session.scalar(
        select(func.count()).select_from(Car).where(Car.user_id == usuario.id)
    )
    assert restantes == 0


@pytest.mark.parametrize(
    "campos",
    [{"year": 1900}, {"year": 2200}, {"km": -1}],
    ids=["ano-antigo-demais", "ano-no-futuro", "km-negativo"],
)
async def test_banco_recusa_carro_invalido(session: AsyncSession, campos: dict[str, int]) -> None:
    session.add(User(cars=[_carro(**campos)]))

    with pytest.raises(IntegrityError):
        await session.commit()
