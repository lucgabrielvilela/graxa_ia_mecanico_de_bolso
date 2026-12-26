"""Ferramenta avaliar_risco: aplica as regras fixas de perigo ao relato do usuário (RNF02).

O LLM pode sugerir um nível, mas a regra fixa só deixa subir, nunca baixar.
Não chama API nem banco: roda o domínio e responde na hora.
"""

from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.domain.risco import AvaliacaoRisco, NivelRisco, avaliar_risco

NOME = "avaliar_risco"
DESCRICAO = (
    "Confere o relato do usuário nas regras fixas de perigo do Graxa.ia (freio "
    "falhando, superaquecimento, luz do óleo, fumaça, cheiro de combustível...) e "
    "devolve o nível de risco: pode rodar, rode com cuidado ou pare o carro. Passe "
    "as palavras do próprio usuário, juntando tudo o que ele contou. Se quiser, "
    "mande o seu palpite de nível: a regra pode subir o nível, nunca baixar."
)
SEM_SINAIS = "Nenhum sinal de perigo nas regras fixas."
NAO_REBAIXAR = "Esse nível vem da regra fixa e não pode ser rebaixado na resposta."


class EntradaRisco(BaseModel):
    relato: str = Field(
        min_length=3,
        max_length=2000,
        description="As palavras do usuário sobre o sintoma, com tudo o que ele contou",
    )
    nivel_sugerido: NivelRisco | None = Field(
        default=None, description="Seu palpite de nível, se tiver um"
    )


def formatar(avaliacao: AvaliacaoRisco) -> str:
    linhas = [f"Nível de risco: {avaliacao.nivel.rotulo}."]
    if avaliacao.sinais:
        linhas.append("Sinais encontrados pela regra fixa:")
        linhas += [f"- {s.sinal.descricao}" for s in avaliacao.sinais]
    else:
        linhas.append(SEM_SINAIS)
    if avaliacao.disparado_por_regra:
        linhas.append(NAO_REBAIXAR)
    return "\n".join(linhas)


def criar_ferramenta() -> BaseTool:
    async def avaliar(
        relato: str, nivel_sugerido: NivelRisco | None = None
    ) -> tuple[str, dict[str, Any]]:
        avaliacao = avaliar_risco(relato, nivel_sugerido)
        artefato = {
            "nivel": avaliacao.nivel.value,
            "disparado_por_regra": avaliacao.disparado_por_regra,
            "sinais": [
                {
                    "sinal": s.sinal.value,
                    "nivel": s.sinal.nivel.value,
                    "descricao": s.sinal.descricao,
                }
                for s in avaliacao.sinais
            ],
        }
        return formatar(avaliacao), artefato

    return StructuredTool.from_function(
        coroutine=avaliar,
        name=NOME,
        description=DESCRICAO,
        args_schema=EntradaRisco,
        response_format="content_and_artifact",
    )
