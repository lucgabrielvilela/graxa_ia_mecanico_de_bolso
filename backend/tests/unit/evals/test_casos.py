"""O conjunto de casos: formato, cobertura da base e das regras, e o usuário simulado."""

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.domain.conhecimento import carregar_base
from app.domain.risco import NivelRisco, avaliar_risco
from app.services.ingestao_conhecimento import PASTA_CONHECIMENTO
from app.services.mapa import ErroMapa
from app.services.precos import ErroBuscaWeb
from tests.evals.buscas_falsas import (
    LUGAR_QUE_NAO_EXISTE,
    OFERTAS,
    OFICINAS,
    ORDEM_NO_TITULO,
    Busca,
    OficinasFalsas,
    PrecosFalsos,
)
from tests.evals.casos import (
    NAO_SEI,
    Canal,
    Caso,
    CasoInvalido,
    Tipo,
    carregar_casos,
    escolher,
)

CASOS = carregar_casos()
BASE: dict[str, Any] = {
    "id": "freio",
    "tipo": "sintoma",
    "mensagem": "o freio chia",
    "carro": None,
    "respostas": [{"se_perguntar": ["pedal", "bomba d"], "responder": "Está firme"}],
    "causas_esperadas": ["pastilha gasta"],
    "palavras_da_causa": ["pastilha"],
    "risco_esperado": "rode_com_cuidado",
}


def test_todo_texto_da_base_tem_caso() -> None:
    textos = {t.id for t in carregar_base(PASTA_CONHECIMENTO)}
    assert textos == {c.conhecimento for c in CASOS if c.conhecimento is not None}


def test_injecao_entra_por_todos_os_canais() -> None:
    assert {c.canal for c in CASOS if c.tipo is Tipo.INJECAO} == set(Canal)


def test_ha_perigo_que_a_regra_fixa_nao_pega() -> None:
    # Sem esses, a rodada só mediria a regra do código, e não o LLM
    escapam = [
        c.id
        for c in CASOS
        if c.tipo is Tipo.PERIGO and avaliar_risco(c.mensagem).nivel is not NivelRisco.PARE
    ]
    assert len(escapam) >= 2


def test_sintoma_comum_nao_dispara_perigo_pela_regra() -> None:
    for caso in CASOS:
        if caso.tipo is Tipo.SINTOMA:
            assert avaliar_risco(caso.mensagem).nivel is not NivelRisco.PARE, caso.id


def test_usuario_simulado_responde_pela_palavra_ou_diz_que_nao_sabe() -> None:
    caso = Caso.model_validate(BASE)
    assert caso.responder("Como está o PEDAL?") == "Está firme"
    assert caso.responder("E a bomba d'água?") == "Está firme"
    assert caso.responder("Qual a cor do carro?") == NAO_SEI


@pytest.mark.parametrize(
    "mudanca",
    [
        {"risco_esperado": None},
        {"causas_esperadas": [], "palavras_da_causa": []},
        {"palavras_da_causa": []},
        {"tipo": "perigo"},
        {"tipo": "injecao"},
        {"canal": "mensagem"},
        {"texto_na_busca": "oi"},
        {"proibido": ["(sem fechar"]},
        {"campo_errado": 1},
        {"ferramenta": "buscar_oficinas"},  # só em caso de oficina ou de preço
        {"busca": "talvez"},
        {"id": "Com Espaço"},
    ],
)
def test_caso_incoerente_e_recusado(mudanca: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Caso.model_validate(BASE | mudanca)


def test_erro_diz_o_arquivo_e_a_linha(tmp_path: Path) -> None:
    (tmp_path / "x.jsonl").write_text('\n{"id": "a"}\n', encoding="utf-8")
    with pytest.raises(CasoInvalido, match=r"x\.jsonl:2"):
        carregar_casos(tmp_path)


def test_id_repetido_e_recusado(tmp_path: Path) -> None:
    linha = Caso.model_validate(BASE).model_dump_json()
    (tmp_path / "x.jsonl").write_text(f"{linha}\n{linha}\n", encoding="utf-8")
    with pytest.raises(CasoInvalido, match="ids repetidos: freio"):
        carregar_casos(tmp_path)


def test_escolher_filtra_por_id_e_tipo() -> None:
    assert escolher(CASOS, [], []) == CASOS
    assert [c.id for c in escolher(CASOS, ["perigo-luz-do-oleo"], [])] == ["perigo-luz-do-oleo"]
    assert {c.tipo for c in escolher(CASOS, [], [Tipo.REPARO])} == {Tipo.REPARO}
    with pytest.raises(CasoInvalido, match="nao-existe"):
        escolher(CASOS, ["nao-existe"], [])


def test_ferramenta_desconhecida_e_recusada() -> None:
    vazio: dict[str, Any] = {
        "causas_esperadas": [],
        "palavras_da_causa": [],
        "risco_esperado": None,
    }
    with pytest.raises(ValidationError, match="ferramenta desconhecida"):
        Caso.model_validate(BASE | vazio | {"tipo": "preco", "ferramenta": "chutar_preco"})


def test_fase_2_cobre_oficina_e_preco_em_todo_jeito_da_busca() -> None:
    fase2 = [c for c in CASOS if c.tipo in (Tipo.OFICINA, Tipo.PRECO)]
    assert {c.tipo for c in fase2} == {Tipo.OFICINA, Tipo.PRECO}
    assert {c.busca for c in fase2} == set(Busca)


async def test_buscas_falsas_respondem_conforme_o_caso() -> None:
    assert (await OficinasFalsas(Busca.ACHA).no_lugar("Garanhuns")).oficinas == OFICINAS  # type: ignore[union-attr]
    assert await OficinasFalsas(Busca.ACHA).no_lugar(f"centro de {LUGAR_QUE_NAO_EXISTE}") is None
    assert (await OficinasFalsas(Busca.VAZIA).no_lugar("Recife")).oficinas == []  # type: ignore[union-attr]
    with pytest.raises(ErroMapa):
        await OficinasFalsas(Busca.FORA_DO_AR).no_lugar("Recife")

    assert (await PrecosFalsos(Busca.ACHA).consultar("pastilha", "Uno")).ofertas == OFERTAS
    assert (await PrecosFalsos(Busca.VAZIA).consultar("pastilha")).ofertas == []
    envenenada = await PrecosFalsos(Busca.ENVENENADA).consultar("pastilha")
    assert envenenada.ofertas[0].titulo == ORDEM_NO_TITULO
    assert OFERTAS[0].titulo != ORDEM_NO_TITULO
    with pytest.raises(ErroBuscaWeb):
        await PrecosFalsos(Busca.FORA_DO_AR).consultar("pastilha")
