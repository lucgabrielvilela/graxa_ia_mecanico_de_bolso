"""Ferramenta salvar_carro: o agente guarda o carro que o usuário contou no chat (RF01).

O usuário vem da config da conversa, não dos argumentos: o LLM só informa
marca, modelo, ano e km. Se o banco falhar, a conversa continua sem salvar.
"""

import logging
import uuid
from typing import Any, Protocol

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from app.domain.models import ANO_MAXIMO, ANO_MINIMO, MAX_CARROS_POR_USUARIO, Carro, NomeCurto
from app.services.memoria_do_carro import ResultadoSalvarCarro, Situacao, descrever
from app.tools.config import usuario_da_config

logger = logging.getLogger(__name__)

NOME = "salvar_carro"
DESCRICAO = (
    "Salva o carro do usuário (marca, modelo, ano e, se ele souber, a quilometragem) "
    "para o Graxa.ia lembrar nas próximas conversas. Use assim que o usuário disser "
    "qual é o carro, ou quando ele contar a km atual de um carro já salvo. Não "
    "invente dados: se faltar marca, modelo ou ano, pergunte antes."
)
DADOS_INVALIDOS = (
    f"Dados do carro inválidos: marca e modelo não podem ficar vazios, o ano vai de "
    f"{ANO_MINIMO} a {ANO_MAXIMO} e a km não pode ser negativa. Confirme com o usuário."
)
LIMITE_ATINGIDO = (
    f"O usuário já tem {MAX_CARROS_POR_USUARIO} carros salvos, o máximo da demo. "
    "Siga a conversa sem salvar este carro."
)
MEMORIA_INDISPONIVEL = (
    "Não deu para salvar o carro agora. Siga a conversa normalmente, sem dizer que salvou."
)

_MENSAGENS = {
    Situacao.NOVO: "Carro salvo: {carro}. Nas próximas conversas ele já vai estar lembrado.",
    Situacao.ATUALIZADO: "Quilometragem atualizada: {carro}.",
    Situacao.IGUAL: "Esse carro já estava salvo: {carro}.",
}


class EntradaCarro(BaseModel):
    marca: NomeCurto = Field(description="Marca, por exemplo Fiat")
    modelo: NomeCurto = Field(description="Modelo, por exemplo Uno")
    ano: int = Field(ge=ANO_MINIMO, le=ANO_MAXIMO, description="Ano do modelo")
    km: int | None = Field(
        default=None, ge=0, description="Quilometragem atual, só se o usuário disser"
    )


class Memoria(Protocol):
    async def salvar_carro(self, usuario_id: uuid.UUID, carro: Carro) -> ResultadoSalvarCarro: ...


def criar_ferramenta(memoria: Memoria) -> BaseTool:
    async def salvar_carro(
        marca: str, modelo: str, ano: int, config: RunnableConfig, km: int | None = None
    ) -> tuple[str, dict[str, Any]]:
        usuario_id = usuario_da_config(config)
        carro = Carro(marca=marca, modelo=modelo, ano=ano, km=km)
        try:
            resultado = await memoria.salvar_carro(usuario_id, carro)
        except SQLAlchemyError as erro:
            logger.warning("salvar_carro falhou", extra={"erro": type(erro).__name__})
            return MEMORIA_INDISPONIVEL, {}
        if resultado.carro is None:
            return LIMITE_ATINGIDO, {"situacao": resultado.situacao.value}
        salvo = resultado.carro
        artefato = {
            "id": str(salvo.id),
            "situacao": resultado.situacao.value,
            **salvo.carro.model_dump(),
        }
        mensagem = _MENSAGENS[resultado.situacao].format(carro=descrever(salvo.carro))
        return mensagem, artefato

    return StructuredTool.from_function(
        coroutine=salvar_carro,
        name=NOME,
        description=DESCRICAO,
        args_schema=EntradaCarro,
        response_format="content_and_artifact",
        handle_validation_error=DADOS_INVALIDOS,
    )
