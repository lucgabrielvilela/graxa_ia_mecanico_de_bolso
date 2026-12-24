import pytest

from app.core.config import ConfigError, Settings, load_settings

URL_VALIDA = "postgresql+asyncpg://graxa:senha@localhost:5432/graxa"


@pytest.fixture(autouse=True)
def ambiente_limpo(monkeypatch: pytest.MonkeyPatch) -> None:
    """Garante que nenhuma variável da máquina vaze para os testes."""
    for nome in ("DATABASE_URL", "ENVIRONMENT"):
        monkeypatch.delenv(nome, raising=False)


def test_carrega_configuracao_das_variaveis_de_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", URL_VALIDA)
    monkeypatch.setenv("ENVIRONMENT", "production")

    settings = load_settings(env_file=None)

    assert str(settings.database_url) == URL_VALIDA
    assert settings.environment == "production"


def test_ambiente_padrao_e_desenvolvimento(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", URL_VALIDA)

    assert load_settings(env_file=None).environment == "development"


def test_falta_de_variavel_obrigatoria_gera_erro_claro() -> None:
    with pytest.raises(ConfigError, match="DATABASE_URL"):
        load_settings(env_file=None)


def test_url_de_banco_invalida_gera_erro_claro(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "mysql://usuario@localhost/banco")

    with pytest.raises(ConfigError, match="DATABASE_URL"):
        load_settings(env_file=None)


def test_ambiente_desconhecido_gera_erro_claro(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", URL_VALIDA)
    monkeypatch.setenv("ENVIRONMENT", "homologacao")

    with pytest.raises(ConfigError, match="ENVIRONMENT"):
        load_settings(env_file=None)


def test_mensagem_de_erro_nao_vaza_o_valor_recebido(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "mysql://usuario:senha-secreta@localhost/banco")

    with pytest.raises(ConfigError) as erro:
        load_settings(env_file=None)

    assert "senha-secreta" not in str(erro.value)


def test_settings_pode_ser_criado_direto_nos_testes() -> None:
    settings = Settings(database_url=URL_VALIDA, environment="test")

    assert settings.environment == "test"
