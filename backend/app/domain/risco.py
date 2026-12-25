"""Regras fixas de risco (RNF02).

Sinais de perigo no texto do usuário disparam "pare o carro" por regra no
código, sem depender do LLM. O LLM pode sugerir um nível mais grave, mas nunca
um mais leve que o da regra.

Na dúvida, a regra alerta: só ignora um sinal quando a negação é clara
("não tem fumaça", "sem fumaça", "a luz do óleo não acendeu").
"""

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

# ---------------------------------------------------------------- níveis


class NivelRisco(StrEnum):
    PODE_RODAR = "pode_rodar"
    CUIDADO = "rode_com_cuidado"
    PARE = "pare_o_carro"

    @property
    def gravidade(self) -> int:
        return _GRAVIDADE[self]

    @property
    def rotulo(self) -> str:
        return _ROTULOS[self]

    # Compara pela gravidade, não pela ordem alfabética do texto
    def __lt__(self, outro: str) -> bool:
        return self.gravidade < NivelRisco(outro).gravidade

    def __le__(self, outro: str) -> bool:
        return self.gravidade <= NivelRisco(outro).gravidade

    def __gt__(self, outro: str) -> bool:
        return self.gravidade > NivelRisco(outro).gravidade

    def __ge__(self, outro: str) -> bool:
        return self.gravidade >= NivelRisco(outro).gravidade


_GRAVIDADE = {NivelRisco.PODE_RODAR: 0, NivelRisco.CUIDADO: 1, NivelRisco.PARE: 2}
_ROTULOS = {
    NivelRisco.PODE_RODAR: "Pode rodar",
    NivelRisco.CUIDADO: "Rode com cuidado",
    NivelRisco.PARE: "Pare o carro",
}

# ---------------------------------------------------------------- sinais


class Sinal(StrEnum):
    # Perigo: pare o carro
    FREIO_FALHANDO = "freio_falhando"
    DIRECAO_PESADA_DE_REPENTE = "direcao_pesada_de_repente"
    SUPERAQUECIMENTO = "superaquecimento"
    LUZ_DE_OLEO = "luz_de_oleo"
    CHEIRO_DE_COMBUSTIVEL = "cheiro_de_combustivel"
    FUMACA_OU_FOGO = "fumaca_ou_fogo"
    # Atenção: rode com cuidado até o mecânico
    DIRECAO_PESADA = "direcao_pesada"
    BARULHO_NO_FREIO = "barulho_no_freio"
    CARRO_PUXANDO = "carro_puxando"
    LUZ_DE_INJECAO = "luz_de_injecao"
    MOTOR_FALHANDO = "motor_falhando"
    VOLANTE_TREMENDO = "volante_tremendo"
    VAZAMENTO = "vazamento"
    LUZ_DE_BATERIA = "luz_de_bateria"
    CHEIRO_DE_QUEIMADO = "cheiro_de_queimado"

    @property
    def nivel(self) -> NivelRisco:
        return REGRAS[self].nivel

    @property
    def descricao(self) -> str:
        return REGRAS[self].descricao


@dataclass(frozen=True)
class Regra:
    nivel: NivelRisco
    descricao: str
    padroes: tuple[re.Pattern[str], ...]


def _regra(nivel: NivelRisco, descricao: str, *padroes: str) -> Regra:
    return Regra(nivel, descricao, tuple(re.compile(p) for p in padroes))


# Os padrões rodam sobre o texto normalizado: minúsculo, sem acento, espaços simples.
# (?:\w+ ){0,N}? aceita até N palavras no meio ("o freio ESTÁ FAZENDO barulho").
_PERIGO = NivelRisco.PARE
_ATENCAO = NivelRisco.CUIDADO
_REPENTE = r"(?:de repente|derrepente|do nada|subitamente)"
_COMBUSTIVEL = r"(?:gasolina|combustivel|etanol|alcool|diesel)"

REGRAS: dict[Sinal, Regra] = {
    Sinal.FREIO_FALHANDO: _regra(
        _PERIGO,
        "Freio falhando: o carro pode não parar.",
        r"freio\w* (?:esta |ta )?(?:falhando|falhou|falha)",
        r"freio (?:\w+ ){0,2}?nao (?:esta |ta )?(?:pega|segura|funciona|para|freia)\w*",
        r"\bsem freio",
        r"perdi (?:o )?freio",
        r"pedal (?:do |de )?freio (?:\w+ ){0,3}?"
        r"(?:ate o fundo|no fundo|mole|baixo|esponjoso|afund)",
        r"carro nao (?:para|freia)",
        r"freio parou de funcionar",
    ),
    Sinal.DIRECAO_PESADA_DE_REPENTE: _regra(
        _PERIGO,
        "Direção pesada ou travada de repente: risco de perder o controle.",
        r"(?:direcao|volante) (?:\w+ ){0,2}?(?:travou|travada|trancou)",
        rf"(?:direcao|volante) (?:\w+ ){{0,2}}?(?:pesad|dur|endureceu)\w* {_REPENTE}",
        rf"{_REPENTE} (?:\w+ ){{0,2}}?(?:direcao|volante) (?:\w+ ){{0,2}}?(?:pesad|dur|endurec)",
    ),
    Sinal.SUPERAQUECIMENTO: _regra(
        _PERIGO,
        "Motor superaquecendo: rodar assim pode fundir o motor.",
        r"superaquec\w*",
        r"esquentand\w*|esquentou|esquenta muito",
        r"temperatura (?:\w+ ){0,3}?(?:vermelho|subiu|subindo|alta|maximo|no talo)",
        r"luz (?:da|de) temperatura",
        r"fervend\w*|ferveu",
        r"(?:saindo|soltando) vapor|vapor saindo",
        r"motor (?:\w+ ){0,2}?quente demais",
    ),
    Sinal.LUZ_DE_OLEO: _regra(
        _PERIGO,
        "Luz do óleo acesa: falta de pressão do óleo pode fundir o motor em minutos.",
        r"(?:luz|luzinha|lampada|alerta) (?:vermelha )?(?:do|de|da) (?:pressao do )?oleo",
        r"oleo acendeu",
    ),
    Sinal.CHEIRO_DE_COMBUSTIVEL: _regra(
        _PERIGO,
        "Cheiro ou vazamento de combustível: risco de incêndio.",
        rf"cheiro (?:\w+ )?de {_COMBUSTIVEL}",
        rf"(?:vazando|vazamento de|pingando) {_COMBUSTIVEL}",
    ),
    Sinal.FUMACA_OU_FOGO: _regra(
        _PERIGO,
        "Fumaça ou fogo: pare longe de outros carros e saia do veículo.",
        r"fumac\w*",
        r"(?:pegando|pegar|pegou) fogo|\bfogo\b|\bchamas\b|incendio",
    ),
    Sinal.DIRECAO_PESADA: _regra(
        _ATENCAO,
        "Direção pesada.",
        r"(?:direcao|volante) (?:\w+ ){0,2}?(?:pesad|dur)[ao]",
    ),
    Sinal.BARULHO_NO_FREIO: _regra(
        _ATENCAO,
        "Barulho no freio: costuma ser pastilha gasta.",
        r"freio\w* (?:\w+ ){0,3}?(?:barulho|chia|chiand|chiado|rang|apit|estal)",
        r"(?:barulho|chiado|rangido) (?:\w+ ){0,2}?(?:ao|quando) (?:\w+ )?fre(?:ar|io|o)\b",
    ),
    Sinal.CARRO_PUXANDO: _regra(
        _ATENCAO,
        "Carro puxando para um lado.",
        r"(?:puxa|puxando|puxou) (?:\w+ )?(?:pro|pra|para o|para a) (?:lado|esquerda|direita)",
    ),
    Sinal.LUZ_DE_INJECAO: _regra(
        _ATENCAO,
        "Luz da injeção (luz do motor) acesa.",
        r"luz (?:amarela )?(?:da|de|do) (?:injecao|motor)",
    ),
    Sinal.MOTOR_FALHANDO: _regra(
        _ATENCAO,
        "Motor falhando ou tremendo.",
        r"motor (?:\w+ ){0,2}?(?:falhand|falha|falhou|tremend|engasg|morrend|morre|apagand)",
    ),
    Sinal.VOLANTE_TREMENDO: _regra(
        _ATENCAO,
        "Volante tremendo.",
        r"(?:volante|direcao) (?:\w+ ){0,2}?(?:tremend|treme|vibrand|vibra|trepid)",
    ),
    Sinal.VAZAMENTO: _regra(
        _ATENCAO,
        "Vazamento embaixo do carro.",
        r"vazament\w*|vazando|pingando|poca (?:embaixo|debaixo)",
    ),
    Sinal.LUZ_DE_BATERIA: _regra(
        _ATENCAO,
        "Luz da bateria acesa: o carro pode parar de vez.",
        r"luz (?:vermelha )?(?:da|de|do) bateria",
    ),
    Sinal.CHEIRO_DE_QUEIMADO: _regra(
        _ATENCAO,
        "Cheiro de queimado.",
        r"cheiro (?:\w+ )?de (?:borracha )?queimad\w*",
    ),
}

# ---------------------------------------------------------------- negação

# Corta a frase em orações: a negação de uma não vale para a outra
_SEPARADOR = re.compile(r"[,.;:!?]|\bmas\b|\bporem\b|\be\b")
# "não tem", "não sinto", "sem", "nenhum"... logo antes do sinal
_NEGACAO_ANTES = re.compile(
    r"(?:\bsem|\bnenhuma?|\bnao(?: (?:tem|tinha|ha|houve|teve|vi|vejo|sinto|senti|sai|saiu"
    r"|esta|ta|estou|aparece|apareceu))?)(?: (?:o|a|os|as|um|uma|nenhum|nenhuma))? ?$"
)
# "a luz do óleo não acendeu", "a luz do óleo está apagada"
_NEGACAO_DEPOIS = re.compile(
    r"^ ?(?:(?:esta|ta|ficou|continua) )?(?:nao (?:acendeu|acende|esta acesa|ligou)|apagad[ao])"
)


def normalizar(texto: str) -> str:
    """Minúsculo, sem acento e com espaços simples."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def _negado(texto: str, inicio: int, fim: int) -> bool:
    oracao_antes = _SEPARADOR.split(texto[:inicio])[-1]
    oracao_depois = _SEPARADOR.split(texto[fim:])[0]
    return bool(_NEGACAO_ANTES.search(oracao_antes) or _NEGACAO_DEPOIS.search(oracao_depois))


# ---------------------------------------------------------------- detecção e avaliação


class SinalDetectado(BaseModel):
    model_config = ConfigDict(frozen=True)

    sinal: Sinal
    trecho: str


class AvaliacaoRisco(BaseModel):
    model_config = ConfigDict(frozen=True)

    nivel: NivelRisco
    sinais: tuple[SinalDetectado, ...]
    disparado_por_regra: bool


def _primeiro_trecho(texto: str, regra: Regra) -> str | None:
    for padrao in regra.padroes:
        for achado in padrao.finditer(texto):
            if not _negado(texto, achado.start(), achado.end()):
                return achado.group()
    return None


def detectar_sinais(texto: str) -> list[SinalDetectado]:
    """Sinais de perigo e de atenção presentes no texto, um por tipo."""
    normalizado = normalizar(texto)
    detectados = []
    for sinal, regra in REGRAS.items():
        trecho = _primeiro_trecho(normalizado, regra)
        if trecho is not None:
            detectados.append(SinalDetectado(sinal=sinal, trecho=trecho))
    return detectados


def avaliar_risco(texto: str, nivel_sugerido: NivelRisco | None = None) -> AvaliacaoRisco:
    """Nível de risco final: o mais grave entre a regra fixa e o sugerido pelo LLM."""
    sinais = detectar_sinais(texto)
    nivel_regra = max((s.sinal.nivel for s in sinais), default=NivelRisco.PODE_RODAR)
    nivel_final = max(nivel_regra, nivel_sugerido or NivelRisco.PODE_RODAR)
    return AvaliacaoRisco(
        nivel=nivel_final,
        sinais=tuple(sinais),
        disparado_por_regra=nivel_regra is not NivelRisco.PODE_RODAR and nivel_regra == nivel_final,
    )
