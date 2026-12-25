"""Textos da base de conhecimento (pasta knowledge/), que viram o RAG na task 10.

Cada texto é um Markdown com um cabeçalho simples entre linhas "---":

    ---
    id: freio-pedal-mole
    titulo: Pedal do freio baixo ou mole
    categoria: freio
    risco: pare_o_carro
    sinais: freio_falhando
    exemplos: o pedal do freio está mole | o pedal vai até o fundo
    ---

e as mesmas seções, nesta ordem (SECOES). O risco é o pior caso que o texto
cobre: nunca pode ser mais leve que o das regras fixas dos sinais (RNF02).
"""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.domain.risco import NivelRisco, Sinal
from app.domain.texto import normalizar

SECOES = (
    "Sintoma",
    "Perguntas que o mecânico faria",
    "Causas prováveis",
    "Nível de risco",
    "O que a oficina vai verificar",
    "Fontes",
)
CATEGORIAS = frozenset({"freio", "motor", "eletrica", "suspensao_direcao", "fluidos"})
CAMPOS = ("id", "titulo", "categoria", "risco", "sinais", "exemplos")

_CABECALHO = re.compile(r"\A---\n(?P<cabecalho>.*?)\n---\n(?P<corpo>.*)\Z", re.DOTALL)
_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_TITULO_SECAO = re.compile(r"^## (.+)$", re.MULTILINE)
_LINK = re.compile(r"https://\S+")

# Cada seção vira um trecho do RAG; Fontes vai junto como metadado, não como trecho
SECOES_DO_RAG = SECOES[:-1]


@dataclass(frozen=True)
class Trecho:
    """Pedaço de um texto que vira um vetor no pgvector."""

    id: str
    texto_id: str
    titulo: str
    categoria: str
    secao: str
    risco: NivelRisco
    conteudo: str
    fontes: tuple[str, ...]

    @property
    def hash(self) -> str:
        # Muda quando o conteúdo muda: a ingestão só recalcula o vetor desses
        return hashlib.sha256(self.conteudo.encode("utf-8")).hexdigest()


class TextoInvalido(ValueError):
    pass


CriarErro = Callable[[str], TextoInvalido]


@dataclass(frozen=True)
class TextoConhecimento:
    id: str
    titulo: str
    categoria: str
    risco: NivelRisco
    sinais: tuple[Sinal, ...]
    exemplos: tuple[str, ...]
    secoes: dict[str, str]

    @property
    def fontes(self) -> tuple[str, ...]:
        return tuple(_LINK.findall(self.secoes["Fontes"]))

    def trechos(self) -> tuple[Trecho, ...]:
        # O título e a seção entram no conteúdo para o vetor saber de que sintoma
        # o trecho fala ("Causas prováveis" sozinho não diz nada)
        return tuple(
            Trecho(
                id=f"{self.id}#{_slug(secao)}",
                texto_id=self.id,
                titulo=self.titulo,
                categoria=self.categoria,
                secao=secao,
                risco=self.risco,
                conteudo=f"{self.titulo}: {secao}\n\n{self.secoes[secao]}",
                fontes=self.fontes,
            )
            for secao in SECOES_DO_RAG
        )


def ler_texto(conteudo: str, nome: str = "<texto>") -> TextoConhecimento:
    def erro(motivo: str) -> TextoInvalido:
        return TextoInvalido(f"{nome}: {motivo}")

    partes = _CABECALHO.match(conteudo.replace("\r\n", "\n"))
    if partes is None:
        raise erro("falta o cabeçalho entre linhas '---'")
    campos = _ler_cabecalho(partes["cabecalho"], erro)

    if not _ID.match(campos["id"]):
        raise erro(f"id inválido: {campos['id']!r} (use minúsculas e hífen)")
    if campos["categoria"] not in CATEGORIAS:
        raise erro(f"categoria desconhecida: {campos['categoria']!r}")
    try:
        risco = NivelRisco(campos["risco"])
        sinais = tuple(Sinal(s.strip()) for s in campos["sinais"].split(",") if s.strip())
    except ValueError as e:
        raise erro(str(e)) from e
    mais_grave = max((s.nivel for s in sinais), default=NivelRisco.PODE_RODAR)
    if risco < mais_grave:
        raise erro(f"risco {risco} é mais leve que o das regras fixas ({mais_grave})")
    exemplos = tuple(e.strip() for e in campos["exemplos"].split("|") if e.strip())
    if not exemplos:
        raise erro("precisa de pelo menos um exemplo de como o usuário fala")

    secoes = _ler_secoes(partes["corpo"], erro)
    if not _LINK.search(secoes["Fontes"]):
        raise erro("a seção Fontes precisa de pelo menos um link https")
    return TextoConhecimento(
        id=campos["id"],
        titulo=campos["titulo"],
        categoria=campos["categoria"],
        risco=risco,
        sinais=sinais,
        exemplos=exemplos,
        secoes=secoes,
    )


def carregar_base(pasta: Path) -> list[TextoConhecimento]:
    textos = [
        ler_texto(arquivo.read_text(encoding="utf-8"), arquivo.name)
        for arquivo in sorted(pasta.glob("*.md"))
        if arquivo.name.lower() != "readme.md"
    ]
    ids = [t.id for t in textos]
    repetidos = sorted({i for i in ids if ids.count(i) > 1})
    if repetidos:
        raise TextoInvalido(f"ids repetidos: {', '.join(repetidos)}")
    return textos


def _ler_cabecalho(cabecalho: str, erro: CriarErro) -> dict[str, str]:
    campos: dict[str, str] = {}
    for linha in cabecalho.splitlines():
        chave, separador, valor = linha.partition(":")
        if not separador:
            raise erro(f"linha do cabeçalho sem ':': {linha!r}")
        campos[chave.strip()] = valor.strip()
    faltando = [c for c in CAMPOS if not campos.get(c) and c != "sinais"]
    if faltando or "sinais" not in campos:
        raise erro(f"faltam campos no cabeçalho: {', '.join(faltando) or 'sinais'}")
    return campos


def _ler_secoes(corpo: str, erro: CriarErro) -> dict[str, str]:
    titulos = _TITULO_SECAO.findall(corpo)
    if tuple(t.strip() for t in titulos) != SECOES:
        raise erro(f"seções devem ser, nesta ordem: {', '.join(SECOES)}")
    pedacos = _TITULO_SECAO.split(corpo)[1:]
    secoes = {pedacos[i].strip(): pedacos[i + 1].strip() for i in range(0, len(pedacos), 2)}
    vazias = [t for t, texto in secoes.items() if not texto]
    if vazias:
        raise erro(f"seções vazias: {', '.join(vazias)}")
    return secoes


def _slug(secao: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normalizar(secao)).strip("-")
