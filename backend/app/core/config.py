"""Configuração lida das variáveis de ambiente.

Se faltar alguma variável obrigatória, o app se recusa a subir com uma mensagem
clara (ConfigError), em vez de quebrar na primeira mensagem do usuário.
"""

from pathlib import Path
from typing import Literal

from pydantic import PostgresDsn, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

# .env na raiz do repositório, usado ao rodar local. No container e no Render
# o arquivo não existe e só as variáveis de ambiente valem.
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"

Environment = Literal["development", "test", "production"]


class ConfigError(RuntimeError):
    """Configuração ausente ou inválida."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    database_url: PostgresDsn
    environment: Environment = "development"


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
