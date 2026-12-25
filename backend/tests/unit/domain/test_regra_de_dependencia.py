"""O domínio não importa nada das outras camadas (regra do documento de arquitetura).

Assim as regras de risco rodam e são testadas sem banco, sem API e sem LLM.
"""

import ast
from pathlib import Path

import pytest

PASTA_DOMINIO = Path(__file__).resolve().parents[3] / "app" / "domain"
PERMITIDOS = {"app.domain"}
PROIBIDOS_DE_FORA = {"fastapi", "sqlalchemy", "langgraph", "langchain_core", "langfuse", "httpx"}


def _imports(arquivo: Path) -> set[str]:
    nomes: set[str] = set()
    for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
        if isinstance(no, ast.Import):
            nomes |= {alias.name for alias in no.names}
        elif isinstance(no, ast.ImportFrom) and no.module:
            nomes.add(no.module)
    return nomes


ARQUIVOS = sorted(PASTA_DOMINIO.glob("*.py"))


def test_pasta_do_dominio_existe() -> None:
    assert ARQUIVOS


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_dominio_nao_importa_outras_camadas(arquivo: Path) -> None:
    for nome in _imports(arquivo):
        if nome.startswith("app."):
            assert any(nome.startswith(p) for p in PERMITIDOS), f"{arquivo.name} importa {nome}"
        assert nome.split(".")[0] not in PROIBIDOS_DE_FORA, f"{arquivo.name} importa {nome}"
