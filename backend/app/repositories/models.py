"""Tabelas do banco (SQLAlchemy 2).

Toda mudança aqui precisa de uma migração nova em alembic/versions.
"""

import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.core.config import EMBEDDING_DIMENSIONS
from app.domain.models import ANO_MAXIMO, ANO_MINIMO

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
    """Usuário do app. Os dados de login entram quando o tipo de login for decidido."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)

    cars: Mapped[list["Car"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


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
