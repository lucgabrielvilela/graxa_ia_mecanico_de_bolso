from pathlib import Path

import pytest

from app.domain.conhecimento import SECOES, TextoInvalido, carregar_base, ler_texto
from app.domain.risco import NivelRisco, Sinal


def _texto(  # noqa: PLR0913 (um parâmetro por campo do texto)
    *,
    risco: str = "pare_o_carro",
    sinais: str = "freio_falhando",
    categoria: str = "freio",
    id_: str = "freio-pedal-mole",
    exemplos: str = "o pedal do freio está mole | vai até o fundo",
    secoes: tuple[str, ...] = SECOES,
    fontes: str = "- Guia: https://exemplo.com/freio",
) -> str:
    corpo = "\n\n".join(
        f"## {s}\n\n{fontes if s == 'Fontes' else 'Conteúdo de ' + s}" for s in secoes
    )
    return (
        f"---\nid: {id_}\ntitulo: Pedal mole\ncategoria: {categoria}\nrisco: {risco}\n"
        f"sinais: {sinais}\nexemplos: {exemplos}\n---\n\n{corpo}\n"
    )


def test_le_um_texto_valido() -> None:
    texto = ler_texto(_texto())

    assert texto.id == "freio-pedal-mole"
    assert texto.risco is NivelRisco.PARE
    assert texto.sinais == (Sinal.FREIO_FALHANDO,)
    assert texto.exemplos == ("o pedal do freio está mole", "vai até o fundo")
    assert tuple(texto.secoes) == SECOES
    assert texto.secoes["Sintoma"] == "Conteúdo de Sintoma"
    assert texto.fontes == ("https://exemplo.com/freio",)


def test_aceita_quebra_de_linha_do_windows_e_sinais_vazios() -> None:
    texto = ler_texto(_texto(risco="rode_com_cuidado", sinais="").replace("\n", "\r\n"))

    assert texto.sinais == ()


def test_varios_sinais_separados_por_virgula() -> None:
    texto = ler_texto(_texto(sinais="direcao_pesada, direcao_pesada_de_repente"))

    assert texto.sinais == (Sinal.DIRECAO_PESADA, Sinal.DIRECAO_PESADA_DE_REPENTE)


@pytest.mark.parametrize(
    ("conteudo", "motivo"),
    [
        ("# sem cabeçalho\n", "cabeçalho"),
        ("---\nid freio\n---\n", "sem ':'"),
        ("---\nid: freio\n---\n", "faltam campos"),
        (_texto().replace("sinais: freio_falhando\n", ""), "faltam campos"),
        (_texto(id_="Freio_Mole"), "id inválido"),
        (_texto(categoria="cambio"), "categoria"),
        (_texto(risco="muito_perigoso"), "muito_perigoso"),
        (_texto(sinais="freio_quebrado"), "freio_quebrado"),
        (_texto(risco="rode_com_cuidado"), "mais leve"),
        (_texto(exemplos=" | "), "exemplo"),
        (_texto(secoes=SECOES[:-1]), "seções"),
        (_texto(secoes=(SECOES[1], SECOES[0], *SECOES[2:])), "seções"),
        (_texto(fontes="sem link nenhum"), "link"),
        (_texto().replace("Conteúdo de Sintoma", ""), "vazias"),
    ],
)
def test_texto_invalido_explica_o_motivo(conteudo: str, motivo: str) -> None:
    with pytest.raises(TextoInvalido, match=motivo):
        ler_texto(conteudo, "teste.md")


def test_erro_diz_qual_arquivo() -> None:
    with pytest.raises(TextoInvalido, match=r"^meu-texto\.md: "):
        ler_texto("nada", "meu-texto.md")


def test_carrega_a_pasta_em_ordem_e_ignora_o_readme(tmp_path: Path) -> None:
    (tmp_path / "b.md").write_text(_texto(id_="b"), encoding="utf-8")
    (tmp_path / "a.md").write_text(_texto(id_="a"), encoding="utf-8")
    (tmp_path / "README.md").write_text("# Como escrever", encoding="utf-8")

    assert [t.id for t in carregar_base(tmp_path)] == ["a", "b"]


def test_ids_repetidos_na_pasta_sao_erro(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text(_texto(id_="igual"), encoding="utf-8")
    (tmp_path / "b.md").write_text(_texto(id_="igual"), encoding="utf-8")

    with pytest.raises(TextoInvalido, match="repetidos: igual"):
        carregar_base(tmp_path)


def test_cada_secao_menos_fontes_vira_um_trecho() -> None:
    trechos = ler_texto(_texto()).trechos()

    assert [t.secao for t in trechos] == list(SECOES[:-1])
    assert trechos[2].id == "freio-pedal-mole#causas-provaveis"
    assert trechos[3].id == "freio-pedal-mole#nivel-de-risco"
    assert trechos[0].conteudo == "Pedal mole: Sintoma\n\nConteúdo de Sintoma"
    assert all(t.fontes == ("https://exemplo.com/freio",) for t in trechos)
    assert all(t.risco is NivelRisco.PARE and t.categoria == "freio" for t in trechos)


def test_hash_do_trecho_muda_so_quando_o_conteudo_muda() -> None:
    antes = ler_texto(_texto()).trechos()[0]
    igual = ler_texto(_texto()).trechos()[0]
    depois = ler_texto(_texto().replace("Conteúdo de Sintoma", "Outro")).trechos()[0]

    assert antes.hash == igual.hash
    assert antes.hash != depois.hash
    assert len(antes.hash) == 64
