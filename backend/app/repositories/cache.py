"""Cache das respostas de serviços de fora, com validade (tabela external_cache)."""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.models import ExternalCache


class RepositorioCache:
    def __init__(self, sessao: AsyncSession) -> None:
        self._sessao = sessao

    async def ler(self, chave: str, agora: datetime) -> Any | None:
        """O valor guardado, ou None se não tem ou se já venceu."""
        return await self._sessao.scalar(
            select(ExternalCache.value).where(
                ExternalCache.key == chave, ExternalCache.expires_at > agora
            )
        )

    async def guardar(self, chave: str, valor: Any, agora: datetime, validade: timedelta) -> None:
        vence = agora + validade
        comando = (
            insert(ExternalCache)
            .values(key=chave, value=valor, expires_at=vence)
            .on_conflict_do_update(
                index_elements=["key"], set_={"value": valor, "expires_at": vence}
            )
        )
        await self._sessao.execute(comando)

    async def apagar_vencidos(self, agora: datetime) -> int:
        resultado = await self._sessao.execute(
            delete(ExternalCache).where(ExternalCache.expires_at <= agora)
        )
        return int(resultado.rowcount)  # type: ignore[attr-defined]
