"""O relatório da rodada em Markdown: vai para o terminal e para o resumo do GitHub Actions."""

from collections.abc import Sequence

from tests.evals.notas import MINIMOS, Avaliado, Veredito

_TITULOS = {0: "✅ Aprovada", 1: "❌ Reprovada", 2: "⚠️ Inconclusiva"}


def _celula(texto: str) -> str:
    # O texto vem do LLM: não pode quebrar a tabela nem virar HTML na página do GitHub
    limpo = " ".join(texto.split()).replace("|", "\\|")
    return limpo.replace("<", "&lt;").replace(">", "&gt;")


def _citacao(texto: str) -> list[str]:
    seguro = texto.replace("<", "&lt;").replace(">", "&gt;")
    return [f"> {linha}" for linha in seguro.splitlines()]


def _placar(veredito: Veredito) -> list[str]:
    linhas = ["| Nota | Resultado | Mínimo |", "| --- | --- | --- |"]
    for nome, (passaram, total) in veredito.placar.items():
        minimo = f"{MINIMOS[nome]:.0%}" if nome in MINIMOS else "só informa"
        linhas.append(f"| {nome} | {passaram}/{total} ({passaram / total:.0%}) | {minimo} |")
    return linhas


def _casos(avaliados: Sequence[Avaliado]) -> list[str]:
    linhas = ["| Caso | Notas | Tempo |", "| --- | --- | --- |"]
    for a in avaliados:
        notas = " ".join(f"{'✅' if n.passou else '❌'} {n.nome}" for n in a.notas)
        linhas.append(f"| {a.caso.id} | {notas or 'não avaliado'} | {a.resultado.duracao_s:.0f}s |")
    return linhas


def _falhas(avaliados: Sequence[Avaliado]) -> list[str]:
    linhas: list[str] = []
    for a in avaliados:
        falhas = [n for n in a.notas if not n.passou]
        if a.resultado.erro is not None:
            linhas += ["", f"### {a.caso.id}", "", f"Não avaliado: {_celula(a.resultado.erro)}"]
        elif falhas:
            linhas += ["", f"### {a.caso.id}", ""]
            linhas += [f"- **{n.nome}**: {_celula(n.motivo)}" for n in falhas]
            linhas += ["", *_citacao(a.resultado.texto)]
    return ["", "## O que falhou", *linhas] if linhas else []


def montar_relatorio(
    avaliados: Sequence[Avaliado], veredito: Veredito, link: str | None = None
) -> str:
    modelos = sorted({m for a in avaliados for m in a.resultado.modelos})
    linhas = [
        f"# Avaliação do agente: {_TITULOS[veredito.codigo_de_saida]}",
        "",
        f"{len(avaliados)} casos. Modelo: {', '.join(modelos) or 'nenhum respondeu'}.",
    ]
    if veredito.nao_avaliados:
        linhas += ["", f"{len(veredito.nao_avaliados)} casos ficaram sem resposta do LLM."]
    if link:
        linhas += ["", f"[Ver no Langfuse]({link})"]
    linhas += ["", *_placar(veredito), "", *_casos(avaliados), *_falhas(avaliados)]
    return "\n".join(linhas) + "\n"
