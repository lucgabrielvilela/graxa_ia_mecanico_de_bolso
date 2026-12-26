"""API do chat de ponta a ponta: Postgres de verdade, agente com LLMs roteirizados."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.agents.orchestrator.grafo import criar_orquestrador
from app.agents.subagents.diagnostico import CONCLUIR, criar_subagente_diagnostico
from app.core.config import Settings
from app.main import create_app
from app.services.limites import LIMITE_DA_CONTA, LIMITE_DE_CONTAS, Limites
from app.services.llm import ServicoLLM
from app.services.memoria_do_carro import MemoriaDoCarro
from app.tools import diagnosticar, salvar_carro
from tests.support.llm_falso import ModeloRoteirizado

CAUSA = {
    "nome": "Pastilha gasta",
    "explicacao": "A pastilha aperta o disco para o carro parar.",
    "confianca": "alta",
    "o_que_o_mecanico_verifica": "A espessura das pastilhas.",
}
TEXTO_FINAL = (
    "O mais provável é a pastilha gasta. Nível de risco: rode com cuidado. "
    "Leve a um mecânico de confiança."
)
TEXTO_PARE = "Pare o carro agora e chame um guincho: fumaça é sinal de perigo."


def _ia(nome: str, args: dict[str, Any]) -> AIMessage:
    chamada = {"name": nome, "args": args, "id": uuid.uuid4().hex, "type": "tool_call"}
    return AIMessage(content="", tool_calls=[chamada])


class Roteiros:
    """Os LLMs falsos do agente; cada teste enche os roteiros antes de mandar mensagem."""

    def __init__(self) -> None:
        self.orquestrador = ModeloRoteirizado(roteiro=[])
        self.subagente = ModeloRoteirizado(roteiro=[])


def _settings(url: str, **campos: Any) -> Settings:
    padrao: dict[str, Any] = {
        "database_url": url,
        "environment": "test",
        "limite_contas_por_ip": 10_000,
        "limite_mensagens_por_ip": 10_000,
        "limite_mensagens_global": 10_000,
    }
    return Settings(**(padrao | campos))


@pytest.fixture
def roteiros() -> Roteiros:
    return Roteiros()


@pytest.fixture
async def montar(migrated_database_url: str, roteiros: Roteiros) -> AsyncIterator[Any]:
    """Fábrica de clientes HTTP para o app, com o agente ligado ao banco de teste."""
    engine = create_async_engine(migrated_database_url)
    memoria = MemoriaDoCarro(async_sessionmaker(engine, expire_on_commit=False))
    abertos: list[httpx.AsyncClient] = []

    async def fabrica(**campos: Any) -> httpx.AsyncClient:
        checkpointer = InMemorySaver()
        sub = criar_subagente_diagnostico(
            ServicoLLM([roteiros.subagente], tentativas=0),
            [salvar_carro.criar_ferramenta(memoria)],
        )
        agente = criar_orquestrador(
            ServicoLLM([roteiros.orquestrador], tentativas=0),
            [diagnosticar.criar_ferramenta(sub, memoria)],
            memoria,
            checkpointer=checkpointer,
        )
        app = create_app(
            _settings(migrated_database_url, **campos), agente=agente, checkpointer=checkpointer
        )
        cliente = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://teste")
        cliente.app = app  # type: ignore[attr-defined]
        abertos.append(cliente)
        return cliente

    yield fabrica
    for cliente in abertos:
        await cliente.aclose()
        await cliente.app.state.engine.dispose()  # type: ignore[attr-defined]
    await engine.dispose()


@pytest.fixture
async def cliente(montar: Any) -> httpx.AsyncClient:
    cliente: httpx.AsyncClient = await montar()
    return cliente


async def _entrar(cliente: httpx.AsyncClient, ip: str | None = None) -> dict[str, str]:
    headers = {"X-Forwarded-For": ip} if ip else {}
    resposta = await cliente.post("/api/sessao", headers=headers)
    assert resposta.status_code == 201, resposta.text
    return {"Authorization": f"Bearer {resposta.json()['token']}"}


async def _nova_conversa(cliente: httpx.AsyncClient, login: dict[str, str]) -> str:
    resposta = await cliente.post("/api/conversas", headers=login)
    assert resposta.status_code == 201
    conversa: str = resposta.json()["id"]
    return conversa


def _eventos(corpo: str) -> list[tuple[str, dict[str, Any]]]:
    eventos = []
    for bloco in corpo.strip().split("\n\n"):
        linhas = dict(linha.split(": ", 1) for linha in bloco.splitlines())
        eventos.append((linhas["event"], json.loads(linhas["data"])["dados"]))
    return eventos


async def _mandar(
    cliente: httpx.AsyncClient, login: dict[str, str], conversa: str, texto: str
) -> list[tuple[str, dict[str, Any]]]:
    resposta = await cliente.post(
        f"/api/conversas/{conversa}/mensagens", headers=login, json={"texto": texto}
    )
    assert resposta.status_code == 200, resposta.text
    assert resposta.headers["content-type"].startswith("text/event-stream")
    return _eventos(resposta.text)


# ---------------------------------------------------------------- sessão anônima


async def test_cria_e_confere_a_sessao(cliente: httpx.AsyncClient) -> None:
    login = await _entrar(cliente)

    resposta = await cliente.get("/api/sessao", headers=login)

    assert resposta.status_code == 200
    uuid.UUID(resposta.json()["usuario_id"])


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer token-inventado"}])
async def test_sem_login_valido_e_401(cliente: httpx.AsyncClient, headers: dict[str, str]) -> None:
    for rota in ("/api/sessao", "/api/conversas", "/api/carros", "/api/historico"):
        resposta = await cliente.get(rota, headers=headers)
        assert resposta.status_code == 401, rota


# ---------------------------------------------------------------- chat


async def test_conversa_completa_com_pergunta(
    cliente: httpx.AsyncClient, roteiros: Roteiros
) -> None:
    login = await _entrar(cliente)
    conversa = await _nova_conversa(cliente, login)
    roteiros.orquestrador.roteiro = [
        _ia(diagnosticar.NOME, {"relato": "chiado ao frear"}),
        TEXTO_FINAL,
    ]
    roteiros.subagente.roteiro = [
        _ia("salvar_carro", {"marca": "Fiat", "modelo": "Uno", "ano": 2012}),
        _ia("perguntar_usuario", {"pergunta": "Desde quando?", "opcoes": ["Hoje", "Faz tempo"]}),
        _ia(CONCLUIR, {"causas": [CAUSA], "nivel_risco": "rode_com_cuidado"}),
    ]

    primeira = await _mandar(cliente, login, conversa, "meu uno 2012 faz chiado ao frear")

    assert [t for t, _ in primeira] == ["etapa", "etapa", "etapa", "pergunta"]
    assert [d["etapa"] for t, d in primeira if t == "etapa"] == [
        "pensando",
        "diagnosticando",
        "salvando_carro",
    ]
    assert primeira[-1][1] == {
        "tipo": "pergunta",
        "pergunta": "Desde quando?",
        "opcoes": ["Hoje", "Faz tempo"],
    }

    segunda = await _mandar(cliente, login, conversa, "Faz tempo")

    assert segunda[0] == ("etapa", {"etapa": "diagnosticando"})
    tipo, resposta = segunda[-1]
    assert tipo == "resposta"
    assert resposta["texto"] == TEXTO_FINAL
    assert resposta["nivel_risco"] == "rode_com_cuidado"
    assert resposta["origem"] == "agente"

    # O que a tela recebe ao reabrir a conversa
    salva = (await cliente.get(f"/api/conversas/{conversa}", headers=login)).json()
    assert [(m["autor"], m["texto"]) for m in salva["mensagens"]] == [
        ("usuario", "meu uno 2012 faz chiado ao frear"),
        ("graxa", "Desde quando?"),
        ("usuario", "Faz tempo"),
        ("graxa", TEXTO_FINAL),
    ]
    assert salva["pergunta_pendente"] is None
    assert salva["ultima_resposta"]["nivel_risco"] == "rode_com_cuidado"

    carros = (await cliente.get("/api/carros", headers=login)).json()
    assert [(c["marca"], c["modelo"], c["ano"]) for c in carros] == [("Fiat", "Uno", 2012)]
    [diagnostico] = (await cliente.get("/api/historico", headers=login)).json()
    assert diagnostico["conversa_id"] == conversa
    assert diagnostico["nivel_risco"] == "rode_com_cuidado"
    assert diagnostico["causas"][0]["nome"] == "Pastilha gasta"

    [resumo] = (await cliente.get("/api/conversas", headers=login)).json()
    assert resumo["id"] == conversa
    assert resumo["titulo"] == "meu uno 2012 faz chiado ao frear"


async def test_pergunta_pendente_aparece_ao_reabrir(
    cliente: httpx.AsyncClient, roteiros: Roteiros
) -> None:
    login = await _entrar(cliente)
    conversa = await _nova_conversa(cliente, login)
    roteiros.orquestrador.roteiro = [_ia(diagnosticar.NOME, {"relato": "barulho"})]
    roteiros.subagente.roteiro = [_ia("perguntar_usuario", {"pergunta": "Onde?", "opcoes": []})]

    await _mandar(cliente, login, conversa, "barulho estranho")
    salva = (await cliente.get(f"/api/conversas/{conversa}", headers=login)).json()

    assert salva["pergunta_pendente"]["pergunta"] == "Onde?"


async def test_alerta_chega_primeiro(cliente: httpx.AsyncClient, roteiros: Roteiros) -> None:
    login = await _entrar(cliente)
    conversa = await _nova_conversa(cliente, login)
    roteiros.orquestrador.roteiro = [TEXTO_PARE]

    eventos = await _mandar(cliente, login, conversa, "tá saindo fumaça do capô")

    assert eventos[0][0] == "alerta"
    assert "Fumaça ou fogo" in eventos[0][1]["texto"]
    assert eventos[-1][1]["nivel_risco"] == "pare_o_carro"


async def test_llm_quebrado_vira_resposta_de_erro(
    cliente: httpx.AsyncClient, roteiros: Roteiros
) -> None:
    login = await _entrar(cliente)
    conversa = await _nova_conversa(cliente, login)
    roteiros.orquestrador.roteiro = [ValueError("quebrou do nada")]

    eventos = await _mandar(cliente, login, conversa, "oi")

    # O LLM quebrou: sai a resposta de erro amigável, com o mecânico, e não um 500
    tipo, resposta = eventos[-1]
    assert tipo == "resposta"
    assert resposta["origem"] == "erro"
    assert "mecânico" in resposta["texto"]


async def test_conversa_de_outra_pessoa_e_404(cliente: httpx.AsyncClient) -> None:
    dono = await _entrar(cliente)
    intruso = await _entrar(cliente)
    conversa = await _nova_conversa(cliente, dono)

    ver = await cliente.get(f"/api/conversas/{conversa}", headers=intruso)
    mandar = await cliente.post(
        f"/api/conversas/{conversa}/mensagens", headers=intruso, json={"texto": "oi"}
    )

    assert ver.status_code == mandar.status_code == 404


async def test_conversa_ocupada_e_409(cliente: httpx.AsyncClient) -> None:
    login = await _entrar(cliente)
    conversa = await _nova_conversa(cliente, login)
    trava = cliente.app.state.travas.setdefault(uuid.UUID(conversa), asyncio.Lock())  # type: ignore[attr-defined]
    await trava.acquire()

    resposta = await cliente.post(
        f"/api/conversas/{conversa}/mensagens", headers=login, json={"texto": "oi"}
    )

    assert resposta.status_code == 409


@pytest.mark.parametrize("texto", ["", "x" * 1001])
async def test_mensagem_vazia_ou_longa_demais(cliente: httpx.AsyncClient, texto: str) -> None:
    login = await _entrar(cliente)
    conversa = await _nova_conversa(cliente, login)

    resposta = await cliente.post(
        f"/api/conversas/{conversa}/mensagens", headers=login, json={"texto": texto}
    )

    assert resposta.status_code == 422


async def test_sem_agente_o_chat_fica_indisponivel(migrated_database_url: str) -> None:
    app = create_app(_settings(migrated_database_url))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://teste"
    ) as cliente:
        login = await _entrar(cliente)
        conversa = await _nova_conversa(cliente, login)

        resposta = await cliente.get(f"/api/conversas/{conversa}", headers=login)

    await app.state.engine.dispose()
    assert resposta.status_code == 503


# ---------------------------------------------------------------- limites


async def test_limite_de_mensagens_por_conta(montar: Any, roteiros: Roteiros) -> None:
    cliente = await montar(limite_mensagens_por_conta=1)
    login = await _entrar(cliente)
    conversa = await _nova_conversa(cliente, login)
    roteiros.orquestrador.roteiro = ["Oi! Me conta o que o carro está fazendo."]

    await _mandar(cliente, login, conversa, "oi")
    bloqueada = await cliente.post(
        f"/api/conversas/{conversa}/mensagens", headers=login, json={"texto": "oi de novo"}
    )

    assert bloqueada.status_code == 429
    assert bloqueada.json()["detail"] == LIMITE_DA_CONTA.format(n=1)
    # A trava foi liberada: a conversa não ficou presa
    assert uuid.UUID(conversa) not in cliente.app.state.travas


async def test_limite_de_contas_por_ip_atras_do_proxy(montar: Any) -> None:
    cliente = await montar(limite_contas_por_ip=1, confiar_no_proxy=True)
    ip = f"10.{uuid.uuid4().int % 250}.0.1"

    await _entrar(cliente, ip)
    bloqueada = await cliente.post("/api/sessao", headers={"X-Forwarded-For": ip})
    # Inventar um IP na frente da lista não engana: vale o último, o do proxy
    disfarcada = await cliente.post("/api/sessao", headers={"X-Forwarded-For": f"1.2.3.4, {ip}"})
    outra_rede = await cliente.post("/api/sessao", headers={"X-Forwarded-For": f"{ip}9"})

    assert bloqueada.status_code == disfarcada.status_code == 429
    assert bloqueada.json()["detail"] == LIMITE_DE_CONTAS
    assert outra_rede.status_code == 201


async def test_contadores_antigos_sao_apagados(montar: Any) -> None:
    cliente = await montar()
    sessoes = cliente.app.state.sessoes
    settings = cliente.app.state.settings
    antigo = Limites(sessoes, settings, hoje=lambda: date(2020, 1, 1))
    await antigo.nova_conta("ip-velho")

    apagados = await Limites(
        sessoes, settings, hoje=lambda: date(2020, 1, 1) + timedelta(days=30)
    ).limpar_antigos()

    assert apagados >= 1


# ---------------------------------------------------------------- começar do zero (LGPD)


async def test_apagar_tudo(cliente: httpx.AsyncClient, roteiros: Roteiros) -> None:
    login = await _entrar(cliente)
    conversa = await _nova_conversa(cliente, login)
    roteiros.orquestrador.roteiro = ["Oi!"]
    await _mandar(cliente, login, conversa, "oi")
    checkpointer = cliente.app.state.checkpointer  # type: ignore[attr-defined]
    config = {"configurable": {"thread_id": conversa}}
    assert await checkpointer.aget_tuple(config) is not None

    resposta = await cliente.delete("/api/sessao", headers=login)

    assert resposta.status_code == 204
    assert await checkpointer.aget_tuple(config) is None
    assert (await cliente.get("/api/sessao", headers=login)).status_code == 401


# ---------------------------------------------------------------- CORS


async def test_cors_libera_so_o_frontend(cliente: httpx.AsyncClient) -> None:
    def preflight(origem: str) -> dict[str, str]:
        return {"Origin": origem, "Access-Control-Request-Method": "POST"}

    liberado = await cliente.options("/api/sessao", headers=preflight("http://localhost:5173"))
    barrado = await cliente.options("/api/sessao", headers=preflight("https://site-estranho.com"))

    assert liberado.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in barrado.headers


# ---------------------------------------------------------------- subida do servidor


async def test_ao_subir_com_chave_abre_o_checkpointer_e_monta_o_agente(
    migrated_database_url: str,
) -> None:
    settings = _settings(migrated_database_url, gemini_api_key=SecretStr("chave-de-teste"))
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        assert app.state.agente is not None
        assert app.state.checkpointer is not None
        # O checkpointer conversa com o Postgres de verdade
        assert await app.state.checkpointer.aget_tuple({"configurable": {"thread_id": "x"}}) is None


async def test_sem_chave_sobe_com_o_chat_desligado(migrated_database_url: str) -> None:
    app = create_app(_settings(migrated_database_url))

    async with app.router.lifespan_context(app):
        assert app.state.agente is None


async def test_atras_do_proxy_sem_cabecalho_usa_o_ip_da_conexao(montar: Any) -> None:
    cliente = await montar(confiar_no_proxy=True)

    resposta = await cliente.post("/api/sessao")

    assert resposta.status_code == 201


async def test_apagar_tudo_sem_checkpointer(migrated_database_url: str) -> None:
    app = create_app(_settings(migrated_database_url))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://teste"
    ) as cliente:
        login = await _entrar(cliente)
        await _nova_conversa(cliente, login)

        resposta = await cliente.delete("/api/sessao", headers=login)

    await app.state.engine.dispose()
    assert resposta.status_code == 204
