"""Cria a extensão pgvector e as tabelas users e cars.

Revision ID: 0001
Revises:
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    # Vetores para o RAG (task 10). No Neon a extensão já vem disponível.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )

    op.create_table(
        "cars",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("brand", sa.String(length=60), nullable=False),
        sa.Column("model", sa.String(length=60), nullable=False),
        sa.Column("year", sa.SmallInteger(), nullable=False),
        sa.Column("km", sa.Integer(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("year BETWEEN 1950 AND 2100", name=op.f("ck_cars_year_range")),
        sa.CheckConstraint("km IS NULL OR km >= 0", name=op.f("ck_cars_km_non_negative")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_cars_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cars")),
    )
    op.create_index(op.f("ix_cars_user_id"), "cars", ["user_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_cars_user_id"), table_name="cars")
    op.drop_table("cars")
    op.drop_table("users")
    op.execute("DROP EXTENSION IF EXISTS vector")
