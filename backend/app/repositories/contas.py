"""Contas anônimas, conversas e contadores de uso."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.models import Budget, Conversation, UsageCounter, User

BYTES_DO_TOKEN = 32
MAX_TITULO = 80


def hash_do_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class ConversaSalva:
    id: uuid.UUID
    titulo: str | None
    criada_em: datetime
    atualizada_em: datetime


class RepositorioContas:
    def __init__(self, sessao: AsyncSession) -> None:
        self._sessao = sessao

    async def criar(self) -> tuple[uuid.UUID, str]:
        """Cria a conta e devolve o token. Ele só aparece aqui: o banco guarda o hash."""
        token = secrets.token_urlsafe(BYTES_DO_TOKEN)
        usuario = User(token_hash=hash_do_token(token))
        self._sessao.add(usuario)
        await self._sessao.flush()
        return usuario.id, token

    async def pelo_token(self, token: str) -> uuid.UUID | None:
        resultado: uuid.UUID | None = await self._sessao.scalar(
            select(User.id).where(User.token_hash == hash_do_token(token))
        )
        return resultado

    async def paradas_desde(self, corte: datetime, limite: int) -> list[uuid.UUID]:
        """Contas criadas antes do corte que não conversaram nem conferiram orçamento depois."""
        conversou = select(Conversation.id).where(
            Conversation.user_id == User.id, Conversation.updated_at >= corte
        )
        conferiu = select(Budget.id).where(Budget.user_id == User.id, Budget.created_at >= corte)
        consulta = (
            select(User.id)
            .where(User.created_at < corte, ~conversou.exists(), ~conferiu.exists())
            .order_by(User.created_at)
            .limit(limite)
        )
        return list((await self._sessao.scalars(consulta)).all())

    async def apagar(self, usuario_id: uuid.UUID) -> None:
        """Apaga a conta; carros, histórico e conversas vão junto (cascata)."""
        await self._sessao.execute(delete(User).where(User.id == usuario_id))


class RepositorioConversas:
    def __init__(self, sessao: AsyncSession) -> None:
        self._sessao = sessao

    async def criar(self, usuario_id: uuid.UUID) -> uuid.UUID:
        conversa = Conversation(user_id=usuario_id)
        self._sessao.add(conversa)
        await self._sessao.flush()
        return conversa.id

    async def listar(self, usuario_id: uuid.UUID, limite: int = 50) -> list[ConversaSalva]:
        conversas = await self._sessao.scalars(
            select(Conversation)
            .where(Conversation.user_id == usuario_id)
            .order_by(Conversation.updated_at.desc(), Conversation.created_at.desc())
            .limit(limite)
        )
        return [ConversaSalva(c.id, c.title, c.created_at, c.updated_at) for c in conversas]

    async def ids(self, usuario_id: uuid.UUID) -> list[uuid.UUID]:
        linhas = await self._sessao.scalars(
            select(Conversation.id).where(Conversation.user_id == usuario_id)
        )
        return list(linhas)

    async def e_do_usuario(self, usuario_id: uuid.UUID, conversa_id: uuid.UUID) -> bool:
        encontrada = await self._sessao.scalar(
            select(Conversation.id).where(
                Conversation.id == conversa_id, Conversation.user_id == usuario_id
            )
        )
        return encontrada is not None

    async def registrar_mensagem(self, conversa_id: uuid.UUID, texto: str) -> None:
        """Marca a conversa como usada agora; a primeira mensagem vira o título."""
        titulo = " ".join(texto.split())[:MAX_TITULO]
        await self._sessao.execute(
            update(Conversation)
            .where(Conversation.id == conversa_id)
            .values(title=func.coalesce(Conversation.title, titulo), updated_at=func.now())
        )


class RepositorioContadores:
    def __init__(self, sessao: AsyncSession) -> None:
        self._sessao = sessao

    async def somar(self, chave: str, dia: date) -> int:
        """Soma 1 no contador do dia e devolve o total, numa operação só (sem corrida)."""
        comando = (
            insert(UsageCounter)
            .values(key=chave, day=dia, count=1)
            .on_conflict_do_update(
                index_elements=["key", "day"], set_={"count": UsageCounter.count + 1}
            )
            .returning(UsageCounter.count)
        )
        total: int = (await self._sessao.execute(comando)).scalar_one()
        return total

    async def apagar_antes_de(self, dia: date) -> int:
        resultado = await self._sessao.execute(delete(UsageCounter).where(UsageCounter.day < dia))
        return int(resultado.rowcount)  # type: ignore[attr-defined]
