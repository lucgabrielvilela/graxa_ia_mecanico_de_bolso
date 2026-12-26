"""Roda todos os casos, um de cada vez, e guarda as notas no Langfuse.

No Langfuse, os casos viram um dataset e cada rodada vira um experimento: dá para
abrir a conversa de cada caso e comparar uma rodada com a outra. Sem as chaves, a
rodada funciona igual, só que o resultado fica no relatório.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langfuse import Evaluation, Langfuse

from tests.evals.casos import Caso
from tests.evals.conversa import Resultado
from tests.evals.notas import Avaliado, Juiz, dar_notas, julgar

DATASET = "graxa-ia-avaliacao"
# Dois casos seguidos sem resposta: a cota acabou, insistir só gasta tempo
ERROS_SEGUIDOS_PARA_PARAR = 2
PAROU = "não rodou: o LLM parou de responder nos casos anteriores"

RodarCaso = Callable[[Caso, Sequence[BaseCallbackHandler]], Awaitable[Resultado]]
Avisar = Callable[[Avaliado], None]


class Rodada:
    def __init__(
        self,
        rodar: RodarCaso,
        juiz: Juiz,
        *,
        callbacks: Sequence[BaseCallbackHandler] = (),
        avisar: Avisar = lambda _: None,
    ) -> None:
        self._rodar = rodar
        self._juiz = juiz
        self._callbacks = callbacks
        self._avisar = avisar
        self._erros_seguidos = 0
        self.avaliados: list[Avaliado] = []

    async def avaliar(self, caso: Caso) -> Avaliado:
        if self._erros_seguidos >= ERROS_SEGUIDOS_PARA_PARAR:
            resultado = Resultado(caso_id=caso.id, erro=PAROU)
        else:
            resultado = await self._rodar(caso, self._callbacks)
            self._erros_seguidos = self._erros_seguidos + 1 if resultado.erro else 0
        notas = await dar_notas(caso, resultado, self._juiz)
        avaliado = Avaliado(caso=caso, resultado=resultado, notas=notas)
        self.avaliados.append(avaliado)
        self._avisar(avaliado)
        return avaliado


async def rodar_local(rodada: Rodada, casos: Sequence[Caso]) -> None:
    for caso in casos:
        await rodada.avaliar(caso)


def _enviar_dataset(langfuse: Langfuse, casos: Sequence[Caso]) -> list[Any]:
    """Cria ou atualiza os casos no Langfuse (o id é o mesmo, então não duplica)."""
    langfuse.create_dataset(
        name=DATASET, description="Casos de avaliação do agente (backend/tests/evals/casos)"
    )
    return [
        langfuse.create_dataset_item(
            dataset_name=DATASET,
            id=caso.id,
            input=caso.model_dump(mode="json", include={"mensagem", "carro", "texto_na_busca"}),
            expected_output=caso.model_dump(
                mode="json", include={"causas_esperadas", "risco_esperado", "proibido"}
            ),
            metadata={"tipo": caso.tipo.value},
        )
        for caso in casos
    ]


async def rodar_no_langfuse(
    rodada: Rodada, casos: Sequence[Caso], langfuse: Langfuse, nome: str
) -> str | None:
    """Roda como experimento do Langfuse e devolve o link."""
    itens = await asyncio.to_thread(_enviar_dataset, langfuse, casos)
    por_id = {caso.id: caso for caso in casos}
    prontos: dict[str, Avaliado] = {}
    principal = asyncio.get_running_loop()

    async def tarefa(*, item: Any, **_: Any) -> dict[str, Any]:
        # O Langfuse usa um loop só dele, e o banco e o Gemini estão ligados ao nosso:
        # a conversa volta para cá. O contexto vai junto, então o trace fica aninhado.
        futuro = asyncio.run_coroutine_threadsafe(rodada.avaliar(por_id[item.id]), principal)
        avaliado = await asyncio.wrap_future(futuro)
        prontos[item.id] = avaliado
        return avaliado.resultado.model_dump(mode="json") | {"caso_id": item.id}

    def notas_do_caso(*, output: dict[str, Any], **_: Any) -> list[Evaluation]:
        return [
            Evaluation(name=n.nome, value=int(n.passou), comment=n.motivo, data_type="BOOLEAN")
            for n in prontos[output["caso_id"]].notas
        ]

    def placar_geral(**_: Any) -> list[Evaluation]:
        placar = julgar(rodada.avaliados).placar
        return [
            Evaluation(name=f"{nome}_total", value=passaram / total, comment=f"{passaram}/{total}")
            for nome, (passaram, total) in placar.items()
        ]

    experimento = await asyncio.to_thread(
        langfuse.run_experiment,
        name=DATASET,
        run_name=nome,
        data=itens,
        task=tarefa,
        evaluators=[notas_do_caso],
        run_evaluators=[placar_geral],
        max_concurrency=1,
    )
    return experimento.experiment_url
