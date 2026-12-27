"""Mascaramento de dados pessoais (RNF05): o que sai de uma foto de orçamento não guarda quem é.

Orçamento e nota fiscal trazem nome, CPF, telefone, placa e endereço do cliente. Antes de
salvar, de mostrar no chat ou de mandar para o LLM, cada um vira um marcador ("[CPF]").
É regra fixa, sem LLM: dá para testar e não falha por cota.

A ordem importa: o mais específico primeiro (CNPJ antes de CPF, CPF antes de telefone),
e no fim qualquer sequência longa de dígitos que sobrou, que pode ser um dos dois sem
pontuação.
"""

import re

CPF = "[CPF]"
CNPJ = "[CNPJ]"
TELEFONE = "[telefone]"
PLACA = "[placa]"
EMAIL = "[e-mail]"
NOME = "[nome]"
ENDERECO = "[endereço]"
NUMERO = "[número]"

_DIGITO_ANTES = r"(?<![\d\w])"
_DIGITO_DEPOIS = r"(?![\d\w])"

_REGRAS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), EMAIL),
    (re.compile(_DIGITO_ANTES + r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}" + _DIGITO_DEPOIS), CNPJ),
    (re.compile(_DIGITO_ANTES + r"\d{3}\.\d{3}\.\d{3}-\d{2}" + _DIGITO_DEPOIS), CPF),
    # (87) 99812-3307, 87 3761-4821, +55 87 99812-3307, 99812-3307, 3761-4821
    (
        re.compile(
            r"(?<![\d\w])(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)?9?\d{4}[-\s]\d{4}" + _DIGITO_DEPOIS
        ),
        TELEFONE,
    ),
    # Placa antiga (ABC-1234) e Mercosul (ABC1D23), sempre em maiúsculas
    (re.compile(r"\b[A-Z]{3}-?\d{4}\b|\b[A-Z]{3}\d[A-Z]\d{2}\b"), PLACA),
    # CPF, CNPJ ou telefone sem pontuação: 10 a 14 dígitos seguidos não é preço nem data
    (re.compile(_DIGITO_ANTES + r"\d{10,14}" + _DIGITO_DEPOIS), NUMERO),
]

# "Cliente: Maria da Silva", "Nome - João", "Endereço: Rua A, 10": o resto da linha sai
_ROTULADOS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"(?im)^(?P<rotulo>[ \t]*(?:cliente|nome|propriet[aá]rio|respons[aá]vel|"
            r"solicitante|contato)[ \t]*[:\-][ \t]*)(?P<valor>\S[^\n]*)$"
        ),
        NOME,
    ),
    (
        re.compile(r"(?im)^(?P<rotulo>[ \t]*endere[cç]o[ \t]*[:\-][ \t]*)(?P<valor>\S[^\n]*)$"),
        ENDERECO,
    ),
]


def mascarar(texto: str) -> str:
    """O mesmo texto com cada dado pessoal trocado por um marcador."""
    for padrao, marcador in _ROTULADOS:
        texto = padrao.sub(rf"\g<rotulo>{marcador}", texto)
    for padrao, marcador in _REGRAS:
        texto = padrao.sub(marcador, texto)
    return texto


def tem_dado_pessoal(texto: str) -> bool:
    """Sobrou algo para mascarar? As avaliações usam para conferir a saída do agente."""
    return mascarar(texto) != texto
