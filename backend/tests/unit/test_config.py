import pytest

from app.core.config import ConfigError, Settings, load_settings

URL_VALIDA = "postgresql+asyncpg://graxa:senha@localhost:5432/graxa"


@pytest.fixture(autouse=True)
def ambiente_limpo(monkeypatch: pytest.MonkeyPatch) -> None:
    """Garante que nenhuma variável da máquina vaze para os testes."""
    for nome in (
        "DATABASE_URL",
        "ENVIRONMENT",
        "LOG_LEVEL",
        "SENTRY_DSN",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "LANGFUSE_BASE_URL",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "GEMINI_FALLBACK_MODEL",
    ):
        monkeypatch.delenv(nome, raising=False)


def test_carrega_configuracao_das_variaveis_de_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", URL_VALIDA)
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("GEMINI_API_KEY", "chave-falsa")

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


def test_sentry_e_langfuse_ficam_desligados_sem_chaves(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", URL_VALIDA)

    settings = load_settings(env_file=None)

    assert settings.sentry_dsn is None
    assert not settings.langfuse_enabled


def test_langfuse_liga_com_as_duas_chaves(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", URL_VALIDA)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-teste")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-teste")

    assert load_settings(env_file=None).langfuse_enabled


def test_langfuse_com_uma_chave_so_gera_erro_claro(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", URL_VALIDA)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-teste")

    with pytest.raises(ConfigError, match="LANGFUSE_SECRET_KEY"):
        load_settings(env_file=None)


def test_segredos_nao_aparecem_ao_imprimir_a_configuracao(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", URL_VALIDA)
    monkeypatch.setenv("SENTRY_DSN", "https://chave-sentry@o1.ingest.sentry.io/1")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-teste")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-segredo")

    texto = repr(load_settings(env_file=None))

    assert "chave-sentry" not in texto
    assert "sk-lf-segredo" not in texto


def test_taxa_de_amostragem_fora_de_0_a_1_gera_erro(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", URL_VALIDA)
    monkeypatch.setenv("LANGFUSE_SAMPLE_RATE", "1.5")

    with pytest.raises(ConfigError, match="LANGFUSE_SAMPLE_RATE"):
        load_settings(env_file=None)


def test_producao_exige_a_chave_do_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", URL_VALIDA)
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(ConfigError, match="GEMINI_API_KEY"):
        load_settings(env_file=None)
