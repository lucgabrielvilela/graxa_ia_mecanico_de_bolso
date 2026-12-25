"""Dados da conversa que chegam às ferramentas pela config do LangGraph.

O usuário vem do login, nunca do LLM: assim o modelo não consegue mexer no
carro de outra pessoa, nem se alguém pedir no chat.
"""

import uuid

from langchain_core.runnables import RunnableConfig

CHAVE_USUARIO = "user_id"
CHAVE_CONVERSA = "thread_id"


class ConfigIncompleta(RuntimeError):
    """A ferramenta foi chamada sem o usuário na config: erro de programação."""


def config_da_conversa(usuario_id: uuid.UUID, conversa_id: str | None = None) -> RunnableConfig:
    configurable: dict[str, object] = {CHAVE_USUARIO: str(usuario_id)}
    if conversa_id is not None:
        configurable[CHAVE_CONVERSA] = conversa_id
    return {"configurable": configurable}


def usuario_da_config(config: RunnableConfig) -> uuid.UUID:
    valor = config.get("configurable", {}).get(CHAVE_USUARIO)
    if valor is None:
        raise ConfigIncompleta(f"faltou '{CHAVE_USUARIO}' na config da conversa")
    return valor if isinstance(valor, uuid.UUID) else uuid.UUID(str(valor))
