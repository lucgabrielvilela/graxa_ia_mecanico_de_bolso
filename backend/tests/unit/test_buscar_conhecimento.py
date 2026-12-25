import pytest
from langchain_core.messages import ToolMessage
from pydantic import ValidationError

from app.domain.risco import NivelRisco
from app.repositories.conhecimento import TrechoEncontrado
from app.services.llm import LLMIndisponivel
from app.tools.buscar_conhecimento import (
    BASE_INDISPONIVEL,
    NADA_ENCONTRADO,
    NOME,
    criar_ferramenta,
    formatar,
)

TRECHO = TrechoEncontrado(
    id="freio-pedal-mole#nivel-de-risco",
    texto_id="freio-pedal-mole",
    titulo="Pedal do freio baixo ou mole",
    secao="Nível de risco",
    risco=NivelRisco.PARE,
    conteudo="Pedal do freio baixo ou mole: Nível de risco\n\nPare o carro.",
    fontes=("https://exemplo.com/a", "https://exemplo.com/b"),
    similaridade=0.81234,
)


class BuscadorFalso:
    def __init__(self, resposta: list[TrechoEncontrado] | Exception) -> None:
        self.resposta = resposta
        self.consultas: list[str] = []

    async def buscar(self, consulta: str) -> list[TrechoEncontrado]:
        self.consultas.append(consulta)
        if isinstance(self.resposta, Exception):
            raise self.resposta
        return self.resposta


async def _chamar(buscador: BuscadorFalso, consulta: str) -> ToolMessage:
    ferramenta = criar_ferramenta(buscador)
    chamada = {"name": NOME, "args": {"consulta": consulta}, "id": "1", "type": "tool_call"}
    mensagem = await ferramenta.ainvoke(chamada)
    assert isinstance(mensagem, ToolMessage)
    return mensagem


def test_formata_titulo_risco_conteudo_e_fontes() -> None:
    texto = formatar([TRECHO])

    assert texto.startswith("### Pedal do freio baixo ou mole (Nível de risco)")
    assert NivelRisco.PARE.rotulo in texto
    assert "Pare o carro." in texto
    assert "- https://exemplo.com/a\n- https://exemplo.com/b" in texto


def test_sem_trechos_avisa_para_nao_inventar() -> None:
    assert formatar([]) == NADA_ENCONTRADO
    assert "Não invente" in NADA_ENCONTRADO


async def test_ferramenta_devolve_texto_e_fontes_como_artefato() -> None:
    buscador = BuscadorFalso([TRECHO])

    mensagem = await _chamar(buscador, "pedal do freio mole")

    assert buscador.consultas == ["pedal do freio mole"]
    assert "Pare o carro." in mensagem.content
    assert mensagem.artifact == [
        {
            "id": "freio-pedal-mole#nivel-de-risco",
            "titulo": "Pedal do freio baixo ou mole",
            "secao": "Nível de risco",
            "similaridade": 0.812,
            "fontes": ["https://exemplo.com/a", "https://exemplo.com/b"],
        }
    ]


async def test_falha_na_busca_nao_derruba_a_conversa() -> None:
    mensagem = await _chamar(BuscadorFalso(LLMIndisponivel("fora")), "pedal do freio mole")

    assert mensagem.content == BASE_INDISPONIVEL
    assert mensagem.artifact == []


async def test_consulta_vazia_ou_gigante_e_recusada() -> None:
    ferramenta = criar_ferramenta(BuscadorFalso([]))

    for consulta in ("", "x" * 501):
        with pytest.raises(ValidationError):
            await ferramenta.ainvoke({"consulta": consulta})


def test_descricao_orienta_o_agente() -> None:
    ferramenta = criar_ferramenta(BuscadorFalso([]))

    assert ferramenta.name == "buscar_conhecimento"
    assert "sintoma" in ferramenta.description
