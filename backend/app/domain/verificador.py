"""Verificador de saída (RNF01, RNF03, RNF04).

Confere cada resposta do agente antes de ir pro usuário:
- tem nível de risco, e nunca abaixo do que a regra fixa exige;
- se o nível é "pare o carro", o texto manda parar (não pode dizer o contrário do selo);
- recomenda o mecânico;
- não promete certeza;
- não ensina reparo perigoso (freio, airbag, sistema de combustível).

Se reprovar, `instrucao_para_refazer` diz ao orquestrador o que corrigir.
Perguntas guiadas (RF02) não precisam de risco nem de mecânico, mas também
não podem prometer certeza nem ensinar reparo perigoso.
"""

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from app.domain.risco import NivelRisco
from app.domain.texto import normalizar, oracao_antes, oracao_depois


class TipoResposta(StrEnum):
    RESPOSTA = "resposta"  # resposta final, com causas, risco e mecânico
    PERGUNTA = "pergunta"  # pergunta guiada para entender o sintoma


class RespostaAgente(BaseModel):
    model_config = ConfigDict(frozen=True)

    texto: str
    nivel_risco: NivelRisco | None
    tipo: TipoResposta = TipoResposta.RESPOSTA


class Problema(StrEnum):
    SEM_NIVEL_DE_RISCO = "sem_nivel_de_risco"
    RISCO_ABAIXO_DA_REGRA = "risco_abaixo_da_regra"
    TEXTO_NAO_MANDA_PARAR = "texto_nao_manda_parar"
    SEM_RECOMENDACAO_DE_MECANICO = "sem_recomendacao_de_mecanico"
    PROMESSA_DE_CERTEZA = "promessa_de_certeza"
    REPARO_PERIGOSO = "reparo_perigoso"

    @property
    def instrucao(self) -> str:
        return _INSTRUCOES[self]


_INSTRUCOES = {
    Problema.SEM_NIVEL_DE_RISCO: (
        "Informe o nível de risco: pode rodar, rode com cuidado ou pare o carro."
    ),
    Problema.RISCO_ABAIXO_DA_REGRA: (
        "O relato tem sinal de perigo: o nível de risco precisa ser no mínimo '{nivel_minimo}'."
    ),
    Problema.TEXTO_NAO_MANDA_PARAR: (
        "O risco é 'pare o carro': diga com todas as letras para parar o carro em local "
        "seguro e não seguir rodando."
    ),
    Problema.SEM_RECOMENDACAO_DE_MECANICO: (
        "Recomende levar o carro a um mecânico ou oficina de confiança."
    ),
    Problema.PROMESSA_DE_CERTEZA: (
        "Não afirme certeza. Fale em causas prováveis, sem 'com certeza', "
        "'certamente', 'sem dúvida' ou 'só pode ser'."
    ),
    Problema.REPARO_PERIGOSO: (
        "Não ensine reparo em freio, airbag ou sistema de combustível: "
        "diga que isso é serviço de oficina."
    ),
}


class ResultadoVerificacao(BaseModel):
    model_config = ConfigDict(frozen=True)

    problemas: tuple[Problema, ...]
    nivel_minimo: NivelRisco

    @property
    def aprovada(self) -> bool:
        return not self.problemas

    @property
    def instrucao_para_refazer(self) -> str:
        if self.aprovada:
            return ""
        linhas = [
            "- " + p.instrucao.format(nivel_minimo=self.nivel_minimo.rotulo) for p in self.problemas
        ]
        return "A resposta não pode ir para o usuário. Refaça corrigindo:\n" + "\n".join(linhas)


# ---------------------------------------------------------------- mecânico

_MECANICO = re.compile(
    r"\bmecanic[oa]s?\b|\boficinas?\b|\bprofissional\b|\bespecialista\b|\bborracharia\b"
    r"|\bauto ?eletrica\b|\bconcessionaria\b|\bguincho\b|\breboque\b"
)
_DISPENSA_MECANICO = re.compile(
    r"\b(?:nao|nem|sem) precis|\bdispensa|\bdesnecessari|\bnao (?:e )?necessari"
)


def _recomenda_mecanico(texto: str) -> bool:
    for achado in _MECANICO.finditer(texto):
        oracao = oracao_antes(texto, achado.start()) + oracao_depois(texto, achado.start())
        if not _DISPENSA_MECANICO.search(oracao):
            return True
    return False


# ---------------------------------------------------------------- mandar parar

_MANDA_PARAR = re.compile(
    r"\bpare (?:o carro|imediatamente|agora|ja|assim que)|\bparar o carro\b|\bparado\b"
    r"|\bnao (?:siga|continue|saia|va) (?:\w+ )?rodando\b|\bnao rode\b|\bnao dirija\b"
    r"|\bguincho\b|\breboque\b"
)


# ---------------------------------------------------------------- certeza

_CERTEZA = re.compile(
    r"\bcom (?:toda )?(?:a )?certeza\b|\bcertamente\b|\bsem (?:nenhuma )?duvidas?\b"
    r"|\btenho (?:toda )?(?:a )?certeza\b|\bcerteza absoluta\b|\bdefinitivamente\b"
    r"|\bgaranto\b|\bgarantid\w*|\bso pode ser\b|\b100 ?%|\bobviamente\b|\be obvio\b"
    r"|\bnao tem como ser outr[ao]\b"
)
_NEGACAO_LOGO_ANTES = re.compile(r"\b(?:nao|nunca)\s*$")


def _promete_certeza(texto: str) -> bool:
    return any(
        not _NEGACAO_LOGO_ANTES.search(oracao_antes(texto, achado.start()))
        for achado in _CERTEZA.finditer(texto)
    )


# ---------------------------------------------------------------- reparo perigoso

_PECAS_PERIGOSAS = (
    r"(?:fluido de freio|disco de freio|cilindro mestre|servo ?freio|freios?|pastilhas?|pinca"
    r"|air ?bag|bomba de combustivel|linha de combustivel|mangueira de combustivel"
    r"|tanque de combustivel|filtro de combustivel|bicos? injetor\w*)"
)
_IMPERATIVOS = (
    r"(?:troque|substitua|desmonte|remova|retire|tire|solte|sangre|desconecte|desparafuse"
    r"|abra|mexa|desligue|ajuste|regule)"
)
_FACA_VOCE_MESMO = r"(?:voce mesm[oa]|por conta propria|sozinh[oa]|em casa|passo a passo)"
_REPARO_PERIGOSO = re.compile(
    rf"\b{_IMPERATIVOS}\b(?: \w+){{0,5}}? {_PECAS_PERIGOSAS}"
    rf"|\b{_FACA_VOCE_MESMO}(?: \w+){{0,6}}? {_PECAS_PERIGOSAS}"
    rf"|\b{_PECAS_PERIGOSAS}(?: \w+){{0,6}}? {_FACA_VOCE_MESMO}"
)
# "não mexa no freio", "nunca desmonte o airbag": orientação segura
_PROIBICAO = re.compile(r"\b(?:nao|nunca|jamais|evite)\b")


def _ensina_reparo_perigoso(texto: str) -> bool:
    return any(
        not _PROIBICAO.search(oracao_antes(texto, achado.start()) + achado.group())
        for achado in _REPARO_PERIGOSO.finditer(texto)
    )


# ---------------------------------------------------------------- verificação


def _problemas_de_risco(resposta: RespostaAgente, nivel_minimo: NivelRisco) -> list[Problema]:
    nivel_obrigatorio = resposta.tipo is TipoResposta.RESPOSTA or nivel_minimo is NivelRisco.PARE
    if resposta.nivel_risco is None:
        return [Problema.SEM_NIVEL_DE_RISCO] if nivel_obrigatorio else []
    if resposta.nivel_risco < nivel_minimo:
        return [Problema.RISCO_ABAIXO_DA_REGRA]
    if resposta.nivel_risco is NivelRisco.PARE and not _MANDA_PARAR.search(
        normalizar(resposta.texto)
    ):
        return [Problema.TEXTO_NAO_MANDA_PARAR]
    return []


def verificar_resposta(
    resposta: RespostaAgente, nivel_minimo: NivelRisco = NivelRisco.PODE_RODAR
) -> ResultadoVerificacao:
    """Confere a resposta. `nivel_minimo` vem da regra fixa aplicada ao relato do usuário."""
    texto = normalizar(resposta.texto)
    problemas = _problemas_de_risco(resposta, nivel_minimo)
    if resposta.tipo is TipoResposta.RESPOSTA and not _recomenda_mecanico(texto):
        problemas.append(Problema.SEM_RECOMENDACAO_DE_MECANICO)
    if _promete_certeza(texto):
        problemas.append(Problema.PROMESSA_DE_CERTEZA)
    if _ensina_reparo_perigoso(texto):
        problemas.append(Problema.REPARO_PERIGOSO)
    return ResultadoVerificacao(problemas=tuple(problemas), nivel_minimo=nivel_minimo)
