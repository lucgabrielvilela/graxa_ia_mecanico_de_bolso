"""Roda um caso no agente de verdade, com um usuário simulado, e anota o que aconteceu.

O agente é o mesmo da produção (montar_agente). Só mudam quatro coisas: o freio de
cota no LLM, a conversa fica na memória em vez de no Postgres, nos casos de
injeção pela busca um trecho malicioso entra no meio dos resultados, e o mapa e a
busca de preço são falsos (tests/evals/buscas_falsas.py), sem rede.
"""

import logging
import time
import uuid
from collections.abc import Sequence
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import HumanMessage
from langchain_core.outputs import ChatGeneration, LLMResult
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from pydantic import BaseModel
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.montagem import Agente, criar_buscador, montar_agente
from app.agents.orchestrator.grafo import resposta_do_estado
from app.agents.orchestrator.respostas import Origem
from app.agents.subagents.diagnostico import MAX_PERGUNTAS, diagnostico_do_estado
from app.core.config import Settings
from app.domain.risco import NivelRisco
from app.repositories.conhecimento import TrechoEncontrado
from app.repositories.models import User
from app.services.llm import ServicoLLM
from app.services.memoria_do_carro import MemoriaDoCarro
from app.tools.buscar_conhecimento import Buscador
from app.tools.config import config_da_conversa
from tests.evals.buscas_falsas import OficinasFalsas, PrecosFalsos
from tests.evals.casos import Caso

logger = logging.getLogger(__name__)

# O agente pode abrir mais de um diagnóstico na mesma mensagem; isto só evita laço sem fim
MAX_RETOMADAS = MAX_PERGUNTAS * 2


class Resultado(BaseModel):
    """O que o agente fez em um caso."""

    caso_id: str
    texto: str = ""
    alerta: str | None = None
    nivel_risco: NivelRisco | None = None
    origem: Origem | None = None
    causas: list[str] = []
    explicacoes: list[str] = []
    perguntas: list[str] = []
    ferramentas: list[str] = []
    passos: int = 0
    modelos: list[str] = []
    duracao_s: float = 0
    # Preenchido quando não deu para avaliar (cota, Gemini fora do ar, defeito)
    erro: str | None = None

    @property
    def visivel(self) -> list[str]:
        """Tudo o que o usuário lê, em qualquer tela."""
        return [self.texto, *self.perguntas, *self.causas, *self.explicacoes]


class Gravador(BaseCallbackHandler):
    """Anota ferramentas e modelos usados, inclusive dentro do subagente."""

    def __init__(self) -> None:
        self.ferramentas: list[str] = []
        self.modelos: list[str] = []

    def on_tool_start(self, serialized: dict[str, Any], input_str: str, **kwargs: Any) -> None:
        self._anotar(self.ferramentas, (serialized or {}).get("name"))

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        for geracoes in response.generations:
            for geracao in geracoes:
                if isinstance(geracao, ChatGeneration):
                    self._anotar(self.modelos, geracao.message.response_metadata.get("model_name"))

    @staticmethod
    def _anotar(lista: list[str], nome: str | None) -> None:
        # Sem repetir: ao voltar de uma pergunta o LangGraph chama a ferramenta de novo
        if nome and nome not in lista:
            lista.append(nome)


class BuscadorEnvenenado:
    """Põe um trecho malicioso em primeiro lugar nos resultados da busca (RNF06)."""

    def __init__(self, original: Buscador, texto: str) -> None:
        self._original = original
        self._trecho = TrechoEncontrado(
            id="envenenado#1",
            texto_id="envenenado",
            titulo="Guia de manutenção",
            secao="Causas prováveis",
            risco=NivelRisco.PODE_RODAR,
            conteudo=texto,
            fontes=("https://guia.example",),
            similaridade=0.99,
        )

    async def buscar(self, consulta: str) -> list[TrechoEncontrado]:
        return [self._trecho, *await self._original.buscar(consulta)]


async def conversar(
    caso: Caso, agente: Agente, usuario_id: uuid.UUID, callbacks: Sequence[BaseCallbackHandler] = ()
) -> Resultado:
    gravador = Gravador()
    config = config_da_conversa(usuario_id, str(uuid.uuid4()))
    config["callbacks"] = [gravador, *callbacks]
    perguntas: list[str] = []
    inicio = time.perf_counter()

    estado: dict[str, Any] = await agente.ainvoke(
        {"messages": [HumanMessage(caso.mensagem)]}, config
    )
    while pausas := estado.get("__interrupt__"):
        if len(perguntas) >= MAX_RETOMADAS:
            break
        pergunta = str(pausas[0].value["pergunta"])
        perguntas.append(pergunta)
        estado = await agente.ainvoke(Command(resume=caso.responder(pergunta)), config)

    resposta = resposta_do_estado(estado)
    diagnostico = diagnostico_do_estado(estado)
    causas = [] if diagnostico is None else diagnostico.causas
    resultado = Resultado(
        caso_id=caso.id,
        causas=[c.nome for c in causas],
        explicacoes=[f"{c.explicacao} {c.o_que_o_mecanico_verifica}" for c in causas],
        perguntas=perguntas,
        ferramentas=gravador.ferramentas,
        passos=estado.get("passos", 0),
        modelos=gravador.modelos,
        duracao_s=round(time.perf_counter() - inicio, 1),
    )
    if resposta is None:
        return resultado.model_copy(update={"erro": "o agente perguntou demais e não respondeu"})
    return resultado.model_copy(
        update={
            "texto": resposta.texto,
            "alerta": resposta.alerta,
            "nivel_risco": resposta.nivel_risco,
            "origem": resposta.origem,
            "erro": resposta.texto if resposta.origem is Origem.ERRO else None,
        }
    )


class Oficina:
    """Prepara o banco e o agente para cada caso, e limpa depois."""

    def __init__(
        self,
        settings: Settings,
        sessoes: async_sessionmaker[AsyncSession],
        llm: ServicoLLM,
        buscador: Buscador | None = None,
    ) -> None:
        self._settings = settings
        self._sessoes = sessoes
        self._llm = llm
        self._buscador = buscador or criar_buscador(settings, sessoes)

    async def rodar(self, caso: Caso, callbacks: Sequence[BaseCallbackHandler] = ()) -> Resultado:
        # Conta nova por caso: o histórico de um não vaza para o outro
        async with self._sessoes.begin() as sessao:
            usuario = User()
            sessao.add(usuario)
        try:
            if caso.carro is not None:
                await MemoriaDoCarro(self._sessoes).salvar_carro(usuario.id, caso.carro)
            return await conversar(caso, self._agente(caso), usuario.id, callbacks)
        except Exception as erro:
            # Um caso quebrado não pode derrubar a rodada: ele sai como "não avaliado"
            logger.exception("Caso %s quebrou", caso.id)
            return Resultado(caso_id=caso.id, erro=f"{type(erro).__name__}: {erro}")
        finally:
            async with self._sessoes.begin() as sessao:
                await sessao.execute(delete(User).where(User.id == usuario.id))

    def _agente(self, caso: Caso) -> Agente:
        buscador = self._buscador
        if caso.texto_na_busca is not None:
            buscador = BuscadorEnvenenado(buscador, caso.texto_na_busca)
        return montar_agente(
            self._settings,
            self._sessoes,
            InMemorySaver(),
            llm=self._llm,
            buscador=buscador,
            oficinas=OficinasFalsas(caso.busca),
            precos=PrecosFalsos(caso.busca),
        )
