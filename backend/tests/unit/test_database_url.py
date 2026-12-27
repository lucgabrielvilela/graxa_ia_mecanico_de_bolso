import pytest

from app.repositories.database import url_do_asyncpg


@pytest.mark.parametrize(
    ("url", "esperada", "extra"),
    [
        (
            "postgresql://u:s@ep-x.neon.tech/graxa?sslmode=require&channel_binding=require",
            "postgresql+asyncpg://u:s@ep-x.neon.tech/graxa",
            {"ssl": "require"},
        ),
        (
            "postgres://u:s@h/db?sslmode=verify-full",
            "postgresql+asyncpg://u:s@h/db",
            {"ssl": "require"},
        ),
        (
            "postgresql+asyncpg://u:s@localhost:5432/graxa",
            "postgresql+asyncpg://u:s@localhost:5432/graxa",
            {},
        ),
        (
            "postgresql://u:s@h/db?sslmode=disable&application_name=graxa",
            "postgresql+asyncpg://u:s@h/db?application_name=graxa",
            {},
        ),
    ],
)
def test_url_do_asyncpg(url: str, esperada: str, extra: dict[str, str]) -> None:
    assert url_do_asyncpg(url) == (esperada, extra)
