"""Faz uma pergunta curta ao Gemini, para conferir a chave e os modelos do .env:
uv run python -m scripts.verificar_llm
"""

import asyncio
import logging
import sys
import time

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.config import load_settings
from app.services.llm import ErroLLM, criar_servico_llm


async def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    settings = load_settings()
    servico = criar_servico_llm(settings)
    print(f"Modelos: {settings.gemini_model} (reserva: {settings.gemini_fallback_model})")

    inicio = time.perf_counter()
    try:
        resposta = await servico.gerar(
            [
                SystemMessage(content="Você é um mecânico. Responda em uma frase curta."),
                HumanMessage(content="O que é a pastilha de freio?"),
            ]
        )
    except ErroLLM as erro:
        print(f"Falhou: {type(erro).__name__}: {erro}")
        return 1

    modelo = resposta.response_metadata.get("model_name", "?")
    print(f"Respondeu ({modelo}, {time.perf_counter() - inicio:.1f} s): {resposta.text}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
