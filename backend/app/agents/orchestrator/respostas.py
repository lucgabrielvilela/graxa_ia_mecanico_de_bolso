"""Textos fixos do orquestrador: não dependem do LLM.

- alerta: a guarda achou sinal de perigo e avisa na hora (RNF02);
- resposta segura: o LLM não acertou a resposta depois de refazer, ou passou do
  limite de passos, e o app responde com um texto montado no código;
- erro: o Gemini está fora ou a cota do dia acabou, e o app ainda orienta.

Todos recomendam o mecânico: nenhuma saída do Graxa.ia dispensa a oficina.
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from app.domain.models import Diagnostico
from app.domain.risco import NivelRisco, SinalDetectado
from app.domain.verificador import TipoResposta
from app.services.llm import CotaEsgotada, ErroLLM

PROCURE_O_MECANICO = "Leve o carro a um mecânico de confiança para ele confirmar o que é."
SEM_RESPOSTA_SEGURA = "Não consegui montar uma resposta segura agora."
FORA_DO_AR = "O mecânico de bolso está fora do ar agora. Tente de novo em alguns instantes."
COTA_DO_DIA = "O mecânico de bolso bateu o limite de uso de hoje e volta amanhã."
SE_FOR_URGENTE = "Se for urgente, procure um mecânico ou chame um guincho."


class Origem(StrEnum):
    AGENTE = "agente"  # o LLM respondeu e o verificador aprovou
    SEGURA = "segura"  # texto montado no código
    ERRO = "erro"  # o LLM não respondeu


class RespostaFinal(BaseModel):
    """O que a API manda para a tela no fim de cada mensagem."""

    model_config = ConfigDict(frozen=True)

    texto: str
    tipo: TipoResposta
    origem: Origem
    nivel_risco: NivelRisco | None = None
    alerta: str | None = None


def alerta(sinais: tuple[SinalDetectado, ...]) -> str | None:
    """Alerta da regra fixa, só para sinais de 'pare o carro'."""
    perigos = [s.sinal.descricao for s in sinais if s.sinal.nivel is NivelRisco.PARE]
    if not perigos:
        return None
    return (
        "Pare o carro assim que der, em local seguro. "
        + " ".join(perigos)
        + " Não siga rodando: chame um guincho ou um mecânico."
    )


def texto_seguro(diagnostico: Diagnostico | None, nivel: NivelRisco) -> str:
    linhas = []
    if diagnostico is not None:
        linhas.append("Pelo que você contou, as causas mais prováveis são:")
        linhas += [f"- {causa.nome}" for causa in diagnostico.causas]
    else:
        linhas.append(SEM_RESPOSTA_SEGURA)
    linhas += [f"Nível de risco: {nivel.rotulo}.", PROCURE_O_MECANICO]
    return "\n".join(linhas)


def resposta_segura(
    diagnostico: Diagnostico | None, nivel_minimo: NivelRisco, aviso: str | None
) -> RespostaFinal:
    nivel = max(nivel_minimo, diagnostico.nivel_risco if diagnostico else NivelRisco.PODE_RODAR)
    return RespostaFinal(
        texto=texto_seguro(diagnostico, nivel),
        tipo=TipoResposta.RESPOSTA,
        origem=Origem.SEGURA,
        nivel_risco=nivel,
        alerta=aviso,
    )


def resposta_de_erro(erro: ErroLLM, nivel_minimo: NivelRisco, aviso: str | None) -> RespostaFinal:
    motivo = COTA_DO_DIA if isinstance(erro, CotaEsgotada) else FORA_DO_AR
    return RespostaFinal(
        texto=f"{motivo} {SE_FOR_URGENTE}",
        tipo=TipoResposta.RESPOSTA,
        origem=Origem.ERRO,
        nivel_risco=nivel_minimo if aviso else None,
        alerta=aviso,
    )
