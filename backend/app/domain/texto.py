"""Utilitários de texto usados pelas regras do domínio."""

import re
import unicodedata

# Corta a frase em orações: a negação de uma não vale para a outra
SEPARADOR_DE_ORACOES = re.compile(r"[,.;:!?]|\bmas\b|\bporem\b|\be\b")


def normalizar(texto: str) -> str:
    """Minúsculo, sem acento e com espaços simples."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def oracao_antes(texto: str, posicao: int) -> str:
    """Trecho da mesma oração que vem antes de `posicao`."""
    return SEPARADOR_DE_ORACOES.split(texto[:posicao])[-1]


def oracao_depois(texto: str, posicao: int) -> str:
    """Trecho da mesma oração que vem depois de `posicao`."""
    return SEPARADOR_DE_ORACOES.split(texto[posicao:])[0]
