"""Ferramenta buscar_oficinas: o agente acha oficinas reais perto de um lugar (RF06).

Os dados vêm do OpenStreetMap. O LLM só pode repetir o que veio daqui: nada de
inventar oficina, telefone ou nota. Se o mapa falhar, a conversa segue sem a lista.
"""

import logging
from typing import Any, Protocol

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.domain.oficinas import ResultadoOficinas
from app.services.mapa import ErroMapa

logger = logging.getLogger(__name__)

NOME = "buscar_oficinas"
DESCRICAO = (
    "Busca oficinas mecânicas e borracharias de verdade perto de um lugar do Brasil, no "
    "OpenStreetMap, com distância, endereço e telefone quando houver. Use quando o usuário "
    "pedir oficina ou mecânico perto. Passe a cidade e, se ele disse, o bairro e o estado, "
    "por exemplo 'Boa Viagem, Recife, PE'. Se ele não disse onde está, pergunte antes."
)
# Mais que isso vira um paredão de texto no chat; a tela de oficinas mostra a lista toda
MAX_NO_CHAT = 5
LUGAR_NAO_ENCONTRADO = (
    "Esse lugar não foi achado no mapa. Peça ao usuário o nome da cidade e o estado."
)
MAPA_INDISPONIVEL = (
    "O mapa está fora do ar agora. Diga isso ao usuário e sugira tentar de novo mais tarde "
    "ou abrir a tela Oficinas perto. Não invente oficinas."
)
_COMO_USAR = (
    "Mostre só estas, com nome, distância e o que tiver de endereço e telefone. Não invente "
    "oficina, telefone, endereço, horário nem nota. Diga que a lista vem do OpenStreetMap, "
    "que pode faltar oficina pequena e que vale ligar antes de ir."
)


class EntradaOficinas(BaseModel):
    lugar: str = Field(
        min_length=2, max_length=120, description="Cidade, e se tiver, bairro e estado"
    )


class Busca(Protocol):
    async def no_lugar(self, texto: str) -> ResultadoOficinas | None: ...


def formatar(resultado: ResultadoOficinas) -> str:
    de_onde = f"de {resultado.lugar}" if resultado.lugar else "do lugar pedido"
    raio_km = max(1, round(resultado.raio_m / 1000))
    if not resultado.oficinas:
        return (
            f"O OpenStreetMap não tem oficina cadastrada a até {raio_km} km {de_onde}. "
            "Não invente oficina: diga isso e sugira perguntar a conhecidos da cidade."
        )
    linhas = [f"Oficinas a até {raio_km} km {de_onde}, mais perto primeiro. {_COMO_USAR}", ""]
    for o in resultado.oficinas[:MAX_NO_CHAT]:
        detalhes = [f"{o.tipo}, a {o.distancia}"]
        if o.endereco:
            detalhes.append(f"endereço: {o.endereco}")
        if o.telefone:
            detalhes.append(f"telefone: {o.telefone}")
        if o.horario:
            detalhes.append(f"horário: {o.horario}")
        linhas.append(f"- {o.nome} ({'; '.join(detalhes)}). Mapa: {o.link}")
    return "\n".join(linhas)


def criar_ferramenta(busca: Busca) -> BaseTool:
    async def buscar_oficinas(lugar: str) -> tuple[str, dict[str, Any]]:
        try:
            resultado = await busca.no_lugar(lugar)
        except ErroMapa as erro:
            logger.warning("buscar_oficinas falhou", extra={"erro": type(erro).__name__})
            return MAPA_INDISPONIVEL, {}
        if resultado is None:
            return LUGAR_NAO_ENCONTRADO, {}
        artefato = {
            "lugar": resultado.lugar,
            "oficinas": [
                {"id": o.id, "nome": o.nome, "distancia": o.distancia, "link": o.link}
                for o in resultado.oficinas[:MAX_NO_CHAT]
            ],
        }
        return formatar(resultado), artefato

    return StructuredTool.from_function(
        coroutine=buscar_oficinas,
        name=NOME,
        description=DESCRICAO,
        args_schema=EntradaOficinas,
        response_format="content_and_artifact",
    )
