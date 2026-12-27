from datetime import UTC

from app.services.limpeza import _agora


def test_relogio_padrao_e_em_utc() -> None:
    assert _agora().tzinfo is UTC
