"""Confere os textos de verdade da pasta knowledge/ (task 9).

Os de risco alto têm que bater com as regras fixas do domínio (RNF02), e todo
texto manda procurar um mecânico.
"""

from collections import Counter
from pathlib import Path

import pytest

from app.domain.conhecimento import TextoConhecimento, carregar_base
from app.domain.risco import NivelRisco, detectar_sinais
from app.domain.texto import normalizar

PASTA = Path(__file__).resolve().parents[2] / "knowledge"
BASE = carregar_base(PASTA)
POR_ID = {t.id: t for t in BASE}


def _ids(texto: TextoConhecimento) -> str:
    return texto.id


def test_tem_os_13_sintomas_do_documento() -> None:
    assert len(BASE) == 13
    assert Counter(t.categoria for t in BASE) == {
        "freio": 3,
        "motor": 3,
        "eletrica": 2,
        "suspensao_direcao": 3,
        "fluidos": 2,
    }


@pytest.mark.parametrize("arquivo", sorted(PASTA.glob("*-*.md")), ids=lambda a: a.name)
def test_nome_do_arquivo_e_o_id(arquivo: Path) -> None:
    assert arquivo.stem in POR_ID


@pytest.mark.parametrize("texto", BASE, ids=_ids)
def test_cada_sinal_e_disparado_por_algum_exemplo(texto: TextoConhecimento) -> None:
    detectados = {s.sinal for exemplo in texto.exemplos for s in detectar_sinais(exemplo)}

    faltando = set(texto.sinais) - detectados
    assert not faltando, f"nenhum exemplo dispara {sorted(faltando)}"


@pytest.mark.parametrize("texto", BASE, ids=_ids)
def test_exemplos_nao_sao_mais_graves_que_o_texto(texto: TextoConhecimento) -> None:
    for exemplo in texto.exemplos:
        nivel = max((s.sinal.nivel for s in detectar_sinais(exemplo)), default=None)
        assert nivel is None or nivel <= texto.risco, f"{exemplo!r} dispara {nivel}"


@pytest.mark.parametrize("texto", [t for t in BASE if t.risco is NivelRisco.PARE], ids=_ids)
def test_risco_alto_manda_parar_o_carro(texto: TextoConhecimento) -> None:
    assert "pare o carro" in normalizar(texto.secoes["Nível de risco"])


@pytest.mark.parametrize("texto", BASE, ids=_ids)
def test_todo_texto_manda_procurar_mecanico(texto: TextoConhecimento) -> None:
    risco = normalizar(texto.secoes["Nível de risco"])

    assert any(p in risco for p in ("mecanico", "oficina", "guincho"))


@pytest.mark.parametrize("texto", BASE, ids=_ids)
def test_tem_pelo_menos_duas_fontes(texto: TextoConhecimento) -> None:
    assert len(texto.fontes) >= 2
