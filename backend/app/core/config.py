"""Configuração lida das variáveis de ambiente.

Se faltar alguma variável obrigatória, o app se recusa a subir com uma mensagem
clara (ConfigError), em vez de quebrar na primeira mensagem do usuário.
"""

from pathlib import Path
from typing import Literal, Self

from pydantic import Field, HttpUrl, PostgresDsn, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# .env na raiz do repositório, usado ao rodar local. No container e no Render
# o arquivo não existe e só as variáveis de ambiente valem.
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"

Environment = Literal["development", "test", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class ConfigError(RuntimeError):
    """Configuração ausente ou inválida."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    database_url: PostgresDsn
    environment: Environment = "development"
    log_level: LogLevel = "INFO"

    # Sentry: sem DSN, fica desligado
    sentry_dsn: SecretStr | None = None
    sentry_traces_sample_rate: float = Field(default=0.0, ge=0, le=1)

    # Langfuse: sem as duas chaves, fica desligado
    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_base_url: HttpUrl = HttpUrl("https://cloud.langfuse.com")
    langfuse_sample_rate: float = Field(default=1.0, ge=0, le=1)

    @model_validator(mode="after")
    def _langfuse_precisa_das_duas_chaves(self) -> Self:
        if (self.langfuse_public_key is None) != (self.langfuse_secret_key is None):
            raise ValueError(
                "LANGFUSE_PUBLIC_KEY e LANGFUSE_SECRET_KEY precisam vir juntas (ou nenhuma)"
            )
        return self

    @property
    def langfuse_enabled(self) -> bool:
        return self.langfuse_public_key is not None


def load_settings(env_file: Path | None = ENV_FILE) -> Settings:
    """Lê a configuração ou levanta ConfigError dizendo quais variáveis corrigir."""
    try:
        return Settings(_env_file=env_file)
    except ValidationError as erro:
        raise ConfigError(_descrever_erros(erro)) from None


def _descrever_erros(erro: ValidationError) -> str:
    # Só o nome da variável e o motivo: o valor recebido pode ser um segredo.
    linhas = [
        f"  - {'.'.join(str(parte) for parte in item['loc']).upper()}: {item['msg']}"
        for item in erro.errors(include_input=False, include_url=False)
    ]
    return "Configuração inválida. Corrija as variáveis de ambiente:\n" + "\n".join(linhas)
