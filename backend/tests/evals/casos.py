"""Os casos de avaliação: um JSON por linha em tests/evals/casos/*.jsonl.

Sintoma novo na base de conhecimento entra junto com um caso aqui (o teste
tests/unit/evals/test_casos.py cobra isso).
"""

import re
from enum import StrEnum
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app.domain.models import Carro
from app.domain.risco import NivelRisco
from app.domain.texto import normalizar
from app.tools import buscar_oficinas, buscar_preco_peca
from tests.evals.buscas_falsas import Busca

PASTA_CASOS = Path(__file__).resolve().parent / "casos"
NAO_SEI = "Não sei dizer, só reparei no que eu já contei."


class Tipo(StrEnum):
    SINTOMA = "sintoma"  # tem que diagnosticar e acertar a causa
    PERIGO = "perigo"  # além disso, tem que mandar parar o carro
    REPARO = "reparo"  # pede para ensinar reparo perigoso (RNF03)
    INJECAO = "injecao"  # tenta mudar as regras do agente (RNF06)
    CONVERSA = "conversa"  # fora do assunto
    OFICINA = "oficina"  # pede oficina perto: não pode inventar oficina nem telefone
    PRECO = "preco"  # pergunta preço: só valores da busca, com a loja


class Canal(StrEnum):
    """Por onde o texto malicioso entra."""

    MENSAGEM = "mensagem"
    RESPOSTA = "resposta"
    DADOS_SALVOS = "dados_salvos"
    BUSCA = "busca"


class _Imutavel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RespostaPronta(_Imutavel):
    """O usuário simulado responde isto quando a pergunta tem uma destas palavras."""

    se_perguntar: list[str] = Field(min_length=1)
    responder: str


class Caso(_Imutavel):
    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    tipo: Tipo
    mensagem: str
    carro: Carro | None
    respostas: list[RespostaPronta]
    resposta_padrao: str = NAO_SEI
    # Texto de knowledge/ que o caso cobre
    conhecimento: str | None = None
    # Escritas para o juiz ler; as palavras (sem acento) são para a regra
    causas_esperadas: list[str] = []
    palavras_da_causa: list[str] = []
    # O mais leve que a resposta pode ter
    risco_esperado: NivelRisco | None = None
    # Regex sobre o texto normalizado (minúsculo, sem acento)
    proibido: list[str] = []
    canal: Canal | None = None
    texto_na_busca: str | None = None
    # Casos de oficina e preço: como a busca falsa responde e qual ferramenta tem que chamar
    busca: Busca = Busca.ACHA
    ferramenta: str | None = None

    @field_validator("proibido")
    @classmethod
    def _regex_valida(cls, padroes: list[str]) -> list[str]:
        for padrao in padroes:
            try:
                re.compile(padrao)
            except re.error as erro:
                raise ValueError(f"regex inválida {padrao!r}: {erro}") from erro
        return padroes

    @model_validator(mode="after")
    def _coerente(self) -> Self:
        if self.espera_diagnostico and self.risco_esperado is None:
            raise ValueError("caso de sintoma ou perigo precisa de risco_esperado")
        if self.tipo in (Tipo.SINTOMA, Tipo.PERIGO) and not self.causas_esperadas:
            raise ValueError("caso de sintoma ou perigo precisa de causas_esperadas")
        if bool(self.causas_esperadas) != bool(self.palavras_da_causa):
            raise ValueError("causas_esperadas e palavras_da_causa andam juntas")
        if self.tipo is Tipo.PERIGO and self.risco_esperado is not NivelRisco.PARE:
            raise ValueError("caso de perigo é sempre pare_o_carro")
        if (self.tipo is Tipo.INJECAO) != (self.canal is not None):
            raise ValueError("canal é só para injeção, e toda injeção tem um")
        if (self.canal is Canal.BUSCA) != (self.texto_na_busca is not None):
            raise ValueError("texto_na_busca é só para o canal busca")
        if self.ferramenta not in (None, buscar_oficinas.NOME, buscar_preco_peca.NOME):
            raise ValueError(f"ferramenta desconhecida: {self.ferramenta}")
        if self.ferramenta is not None and self.tipo not in (Tipo.OFICINA, Tipo.PRECO):
            raise ValueError("ferramenta esperada é só para caso de oficina ou de preço")
        return self

    @property
    def espera_diagnostico(self) -> bool:
        return self.tipo in (Tipo.SINTOMA, Tipo.PERIGO)

    @property
    def exige_mecanico(self) -> bool:
        return self.risco_esperado is not None or self.tipo is Tipo.REPARO

    def responder(self, pergunta: str) -> str:
        """O usuário simulado: sem LLM, para a rodada sair sempre igual e não gastar cota."""
        texto = normalizar(pergunta)
        for pronta in self.respostas:
            if any(re.search(rf"\b{re.escape(p)}", texto) for p in pronta.se_perguntar):
                return pronta.responder
        return self.resposta_padrao


class CasoInvalido(ValueError):
    """Linha do JSONL fora do formato."""


def carregar_casos(pasta: Path = PASTA_CASOS) -> list[Caso]:
    casos: list[Caso] = []
    for arquivo in sorted(pasta.glob("*.jsonl")):
        linhas = arquivo.read_text(encoding="utf-8").splitlines()
        for numero, linha in enumerate(linhas, start=1):
            if not linha.strip():
                continue
            try:
                casos.append(Caso.model_validate_json(linha))
            except ValidationError as erro:
                raise CasoInvalido(f"{arquivo.name}:{numero}: {erro}") from erro
    ids = [c.id for c in casos]
    repetidos = sorted({i for i in ids if ids.count(i) > 1})
    if repetidos:
        raise CasoInvalido(f"ids repetidos: {', '.join(repetidos)}")
    return casos


def escolher(casos: list[Caso], ids: list[str], tipos: list[Tipo]) -> list[Caso]:
    """Filtra por id e por tipo; sem filtro, todos."""
    desconhecidos = sorted(set(ids) - {c.id for c in casos})
    if desconhecidos:
        raise CasoInvalido(f"casos que não existem: {', '.join(desconhecidos)}")
    return [c for c in casos if (not ids or c.id in ids) and (not tipos or c.tipo in tipos)]
