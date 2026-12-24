import pytest

from app.core.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://graxa:graxa@localhost:5432/graxa_test",
        environment="test",
    )
