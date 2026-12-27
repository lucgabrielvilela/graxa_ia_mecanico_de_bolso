"""Tabelas do banco (SQLAlchemy 2).

Toda mudança aqui precisa de uma migração nova em alembic/versions.
"""

import uuid
from datetime import date, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.core.config import EMBEDDING_DIMENSIONS
from app.domain.models import ANO_MAXIMO, ANO_MINIMO
from app.domain.orcamento import TipoItem
from app.domain.risco import NivelRisco

# Nomes fixos para índices e constraints, para as migrações saírem sempre iguais
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class User(TimestampMixin, Base):
    """Conta anônima, uma por aparelho: sem nome, sem e-mail, sem senha.

    O navegador guarda o token; o banco guarda só o sha256 dele. Quem vê o banco
    não consegue entrar na conta de ninguém.
    """

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)

    cars: Mapped[list["Car"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class Conversation(TimestampMixin, Base):
    """Uma conversa do chat. O id é o thread_id do checkpointer do LangGraph."""

    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_user_id_updated_at", "user_id", "updated_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Primeira mensagem, encurtada, para a lista de conversas
    title: Mapped[str | None] = mapped_column(String(80))

    user: Mapped[User] = relationship(back_populates="conversations")


class UsageCounter(Base):
    """Contador de uso por dia (limites que protegem a cota grátis do Gemini)."""

    __tablename__ = "usage_counters"

    # "usuario:<id>", "ip:<ip>", "sessao-ip:<ip>" ou "global"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)


class ExternalCache(Base):
    """Resposta de serviço de fora (OpenStreetMap, e depois o Tavily) guardada por uns dias.

    As regras de uso do OpenStreetMap pedem cache, e assim a mesma busca não sai duas vezes.
    """

    __tablename__ = "external_cache"

    # "oficinas:<lat>,<lon>:<raio>", "lugar:<texto>"...
    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Car(TimestampMixin, Base):
    """Carro cadastrado pelo usuário no chat (RF01)."""

    __tablename__ = "cars"
    __table_args__ = (
        CheckConstraint(f"year BETWEEN {ANO_MINIMO} AND {ANO_MAXIMO}", name="year_range"),
        CheckConstraint("km IS NULL OR km >= 0", name="km_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Apagar o usuário apaga os carros dele (LGPD: "apagar meus dados")
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    brand: Mapped[str] = mapped_column(String(60))
    model: Mapped[str] = mapped_column(String(60))
    year: Mapped[int] = mapped_column(SmallInteger)
    km: Mapped[int | None] = mapped_column(Integer)

    user: Mapped[User] = relationship(back_populates="cars")
    diagnoses: Mapped[list["Diagnosis"]] = relationship(
        back_populates="car", cascade="all, delete-orphan", passive_deletes=True
    )


_RISCOS = ", ".join(f"'{nivel.value}'" for nivel in NivelRisco)


class Diagnosis(TimestampMixin, Base):
    """Diagnóstico já dado para um carro: o histórico do RF05."""

    __tablename__ = "diagnoses"
    __table_args__ = (
        CheckConstraint(f"risk IN ({_RISCOS})", name="risk_valid"),
        # O histórico é lido do mais novo para o mais antigo
        Index("ix_diagnoses_car_id_created_at", "car_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Apagar o carro (ou o usuário) apaga o histórico dele
    car_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cars.id", ondelete="CASCADE"))
    # Conversa (thread do LangGraph) em que o diagnóstico saiu
    conversation_id: Mapped[str | None] = mapped_column(String(64))
    symptom: Mapped[str] = mapped_column(Text)
    risk: Mapped[str] = mapped_column(String(20))
    # Causas prováveis como o domínio as valida (lista de CausaProvavel)
    causes: Mapped[list[dict[str, str]]] = mapped_column(JSONB)

    car: Mapped[Car] = relationship(back_populates="diagnoses")


class KnowledgeChunk(TimestampMixin, Base):
    """Trecho da base de conhecimento com o vetor para a busca do RAG.

    Preenchida pelo script de ingestão a partir da pasta knowledge/.
    """

    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        # HNSW pela distância de cosseno: busca rápida mesmo quando a base crescer
        Index(
            "ix_knowledge_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    # "<id do texto>#<seção>", por exemplo "freio-pedal-mole#causas-provaveis"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    text_id: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(40))
    section: Mapped[str] = mapped_column(String(60))
    risk: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    sources: Mapped[list[str]] = mapped_column(ARRAY(Text))
    # sha256 do conteúdo e modelo usado: se nenhum dos dois mudou, o vetor não é recalculado
    content_hash: Mapped[str] = mapped_column(String(64))
    embedding_model: Mapped[str] = mapped_column(String(60))
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))


_TIPOS_DE_ITEM = ", ".join(f"'{tipo.value}'" for tipo in TipoItem)


class Budget(TimestampMixin, Base):
    """Orçamento que o usuário conferiu (RF09): alimenta a base de preço da cidade (RF10).

    Só texto mascarado entra aqui; a foto nunca é guardada (RNF05).
    """

    __tablename__ = "budgets"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Apagar o usuário apaga os orçamentos dele (LGPD: "apagar meus dados")
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # Nome da cidade sem acento, caixa nem UF: é por ela que a base é consultada
    city_key: Mapped[str] = mapped_column(String(80), index=True)
    city: Mapped[str] = mapped_column(String(80))
    shop: Mapped[str | None] = mapped_column(String(120))
    budget_date: Mapped[date | None] = mapped_column(Date)

    items: Mapped[list["BudgetItem"]] = relationship(
        back_populates="budget", cascade="all, delete-orphan", passive_deletes=True
    )


class BudgetItem(Base):
    """Uma linha do orçamento: peça, mão de obra ou outro, com o valor."""

    __tablename__ = "budget_items"
    __table_args__ = (
        CheckConstraint(f"kind IN ({_TIPOS_DE_ITEM})", name="kind_valid"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("total >= 0", name="total_non_negative"),
        # A comparação procura o mesmo item (pela chave) do mesmo tipo
        Index("ix_budget_items_item_key_kind", "item_key", "kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    budget_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("budgets.id", ondelete="CASCADE"), index=True
    )
    description: Mapped[str] = mapped_column(String(120))
    # "pastilha freio": junta o mesmo item escrito de jeitos diferentes
    item_key: Mapped[str | None] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False))
    total: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False))
    unit_price: Mapped[float] = mapped_column(Numeric(12, 2, asdecimal=False))

    budget: Mapped[Budget] = relationship(back_populates="items")
