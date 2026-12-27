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

# Tamanho do vetor dos embeddings (output_dimensionality). É o tamanho da coluna
# no banco: mudar exige migração nova.
EMBEDDING_DIMENSIONS = 768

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

    # Gemini (LLM): obrigatório em produção
    gemini_api_key: SecretStr | None = None
    # Chave de outro projeto do Google, só para as avaliações: cada projeto tem a sua
    # cota grátis, então rodar a avaliação não deixa o site sem resposta
    gemini_api_key_avaliacao: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash"
    gemini_fallback_model: str = "gemini-3.5-flash-lite"
    llm_timeout_s: float = Field(default=30, gt=0, le=120)
    llm_max_output_tokens: int = Field(default=1024, ge=64, le=8192)
    llm_temperature: float = Field(default=0.2, ge=0, le=2)
    llm_retries: int = Field(default=2, ge=0, le=5)
    # Tokens de raciocínio antes de responder. 0 = desligado: a resposta começa bem mais
    # rápido (RNF09). Aumentar só se a avaliação mostrar que a qualidade precisa.
    # Vale só para o modelo principal: o de reserva (Flash-Lite) recusa o parâmetro.
    llm_thinking_budget: int = Field(default=0, ge=0, le=24576)

    # RAG: o modelo de embeddings tem que ser o mesmo na ingestão e na busca.
    # Trocar de modelo exige rodar a ingestão de novo (ela recalcula tudo sozinha).
    embedding_model: str = "gemini-embedding-2"
    rag_resultados: int = Field(default=4, ge=1, le=10)
    # Abaixo disso o trecho não tem a ver com a pergunta e não vai pro agente
    rag_similaridade_minima: float = Field(default=0.68, ge=0, le=1)

    # API: de onde o frontend pode chamar (a Vercel em produção)
    cors_origens: list[str] = ["http://localhost:5173"]
    # No Render o IP do usuário vem no X-Forwarded-For; local, vem direto da conexão
    confiar_no_proxy: bool = False

    # Limites por dia da demo aberta (protegem a cota grátis do Gemini)
    limite_mensagens_por_conta: int = Field(default=30, ge=1)
    limite_mensagens_por_ip: int = Field(default=100, ge=1)
    limite_mensagens_global: int = Field(default=400, ge=1)
    limite_contas_por_ip: int = Field(default=10, ge=1)
    # Conta sem uso há tantos dias é apagada pela limpeza (LGPD: não guardar à toa)
    dias_conta_parada: int = Field(default=30, ge=7)

    # Oficinas perto (OpenStreetMap). Os servidores públicos são grátis, com regra de uso justo.
    nominatim_url: str = "https://nominatim.openstreetmap.org"
    overpass_urls: list[str] = [
        "https://overpass-api.de/api/interpreter",
        "https://overpass.private.coffee/api/interpreter",
    ]
    mapa_timeout_s: float = Field(default=25, gt=0, le=60)
    # Começa perto; se achar pouca oficina, abre para o raio máximo (cidade pequena)
    oficinas_raio_m: int = Field(default=5000, ge=500, le=50000)
    oficinas_raio_maximo_m: int = Field(default=20000, ge=500, le=50000)
    oficinas_minimo: int = Field(default=3, ge=1, le=20)
    oficinas_resultados: int = Field(default=10, ge=1, le=50)
    oficinas_cache_dias: int = Field(default=7, ge=1, le=90)
    limite_buscas_por_conta: int = Field(default=20, ge=1)
    limite_buscas_global: int = Field(default=500, ge=1)

    # Preço de peça e serviço (Tavily). O plano grátis tem ~1000 buscas por mês.
    # Sem a chave o resto do app funciona e a consulta de preço avisa que está desligada.
    tavily_api_key: SecretStr | None = None
    tavily_url: str = "https://api.tavily.com/search"
    precos_timeout_s: float = Field(default=20, gt=0, le=60)
    precos_paginas: int = Field(default=8, ge=1, le=20)
    precos_resultados: int = Field(default=6, ge=1, le=20)
    precos_cache_dias: int = Field(default=7, ge=1, le=90)
    limite_precos_por_conta: int = Field(default=10, ge=1)
    limite_precos_global: int = Field(default=30, ge=1)

    # Orçamento por foto (Gemini com visão). A foto não é guardada; só o texto mascarado.
    orcamento_foto_max_bytes: int = Field(default=5_000_000, ge=100_000, le=20_000_000)
    # A leitura devolve até 30 itens: precisa de mais espaço que uma resposta do chat
    orcamento_max_output_tokens: int = Field(default=4096, ge=512, le=8192)
    limite_leituras_por_conta: int = Field(default=5, ge=1)
    limite_leituras_global: int = Field(default=100, ge=1)

    @model_validator(mode="after")
    def _langfuse_precisa_das_duas_chaves(self) -> Self:
        if (self.langfuse_public_key is None) != (self.langfuse_secret_key is None):
            raise ValueError(
                "LANGFUSE_PUBLIC_KEY e LANGFUSE_SECRET_KEY precisam vir juntas (ou nenhuma)"
            )
        return self

    @model_validator(mode="after")
    def _producao_precisa_do_gemini(self) -> Self:
        if self.environment == "production" and self.gemini_api_key is None:
            raise ValueError("GEMINI_API_KEY é obrigatória em produção")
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
