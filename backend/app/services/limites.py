"""Limites de uso da demo: protegem a cota grátis do Gemini de abuso.

Três camadas para mensagens (por conta, por IP e um teto global do dia) e uma
para contas novas por IP, senão bastaria criar outra conta para burlar o limite.
As buscas de oficina têm limite próprio (o OpenStreetMap é grátis, mas com uso justo), e
as consultas de preço também (o plano grátis do Tavily tem poucas buscas por mês).
Os contadores ficam no Postgres, então valem mesmo se o servidor reiniciar.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.repositories.contas import RepositorioContadores

DIAS_GUARDADOS = 7

LIMITE_DA_CONTA = "Você chegou no limite de {n} mensagens por dia da demo. Volta amanhã!"
LIMITE_DO_IP = "Saiu muita mensagem da sua rede hoje. Volta amanhã!"
LIMITE_GLOBAL = (
    "A demo bateu o limite de uso de hoje (o Graxa.ia roda no plano grátis). Volta amanhã!"
)
LIMITE_DE_CONTAS = "Muitas contas novas criadas na sua rede hoje. Tenta de novo amanhã."
LIMITE_DE_BUSCAS = "Você chegou no limite de {n} buscas de oficina por dia da demo. Volta amanhã!"
LIMITE_GLOBAL_DE_BUSCAS = "A demo bateu o limite de buscas de oficina de hoje. Volta amanhã!"
LIMITE_DE_LEITURAS = (
    "Você chegou no limite de {n} fotos de orçamento por dia da demo. Volta amanhã!"
)
LIMITE_GLOBAL_DE_LEITURAS = "A demo bateu o limite de fotos de orçamento de hoje. Volta amanhã!"
LIMITE_DE_CONFERENCIAS = (
    "Você chegou no limite de {n} orçamentos conferidos por dia da demo. Volta amanhã!"
)
LIMITE_DE_PRECOS = "Você chegou no limite de {n} consultas de preço por dia da demo. Volta amanhã!"
LIMITE_GLOBAL_DE_PRECOS = "A demo bateu o limite de consultas de preço de hoje. Volta amanhã!"


def hoje_utc() -> date:
    return datetime.now(UTC).date()


class Limites:
    def __init__(
        self,
        sessoes: async_sessionmaker[AsyncSession],
        settings: Settings,
        hoje: Callable[[], date] = hoje_utc,
    ) -> None:
        self._sessoes = sessoes
        self._settings = settings
        self._hoje = hoje

    async def mensagem(self, usuario_id: uuid.UUID, ip: str) -> str | None:
        """Conta uma mensagem. Devolve o aviso se passou de algum limite, senão None."""
        s = self._settings
        return await self._contar(
            [
                (f"usuario:{usuario_id}", s.limite_mensagens_por_conta, LIMITE_DA_CONTA),
                (f"ip:{ip}", s.limite_mensagens_por_ip, LIMITE_DO_IP),
                ("global", s.limite_mensagens_global, LIMITE_GLOBAL),
            ]
        )

    async def busca(self, usuario_id: uuid.UUID) -> str | None:
        """Conta uma busca de oficina. Devolve o aviso se passou do limite, senão None."""
        s = self._settings
        return await self._contar(
            [
                (f"buscas:{usuario_id}", s.limite_buscas_por_conta, LIMITE_DE_BUSCAS),
                ("buscas-global", s.limite_buscas_global, LIMITE_GLOBAL_DE_BUSCAS),
            ]
        )

    async def preco(self, usuario_id: uuid.UUID) -> str | None:
        """Conta uma consulta de preço. Devolve o aviso se passou do limite, senão None."""
        s = self._settings
        return await self._contar(
            [
                (f"precos:{usuario_id}", s.limite_precos_por_conta, LIMITE_DE_PRECOS),
                ("precos-global", s.limite_precos_global, LIMITE_GLOBAL_DE_PRECOS),
            ]
        )

    async def leitura(self, usuario_id: uuid.UUID) -> str | None:
        """Conta uma foto de orçamento lida. Devolve o aviso se passou do limite, senão None."""
        s = self._settings
        return await self._contar(
            [
                (f"leituras:{usuario_id}", s.limite_leituras_por_conta, LIMITE_DE_LEITURAS),
                ("leituras-global", s.limite_leituras_global, LIMITE_GLOBAL_DE_LEITURAS),
            ]
        )

    async def conferencia(self, usuario_id: uuid.UUID) -> str | None:
        """Conta um orçamento conferido (cada um pode buscar preço na web)."""
        s = self._settings
        return await self._contar(
            [
                (f"conferencias:{usuario_id}", s.limite_leituras_por_conta, LIMITE_DE_CONFERENCIAS),
                ("conferencias-global", s.limite_leituras_global, LIMITE_GLOBAL_DE_LEITURAS),
            ]
        )

    async def preco_global(self) -> str | None:
        """Conta uma consulta de preço do agente (no chat a conta já tem limite de mensagens)."""
        s = self._settings
        return await self._contar(
            [("precos-global", s.limite_precos_global, LIMITE_GLOBAL_DE_PRECOS)]
        )

    async def _contar(self, regras: list[tuple[str, int, str]]) -> str | None:
        async with self._sessoes.begin() as sessao:
            contadores = RepositorioContadores(sessao)
            for chave, limite, aviso in regras:
                if await contadores.somar(chave, self._hoje()) > limite:
                    return aviso.format(n=limite)
        return None

    async def nova_conta(self, ip: str) -> str | None:
        async with self._sessoes.begin() as sessao:
            total = await RepositorioContadores(sessao).somar(f"sessao-ip:{ip}", self._hoje())
        return LIMITE_DE_CONTAS if total > self._settings.limite_contas_por_ip else None

    async def limpar_antigos(self) -> int:
        async with self._sessoes.begin() as sessao:
            corte = self._hoje() - timedelta(days=DIAS_GUARDADOS)
            return await RepositorioContadores(sessao).apagar_antes_de(corte)
