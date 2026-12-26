"""Cache das respostas de serviços de fora (OpenStreetMap, Tavily).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "external_cache",
        sa.Column("key", sa.String(length=200), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_external_cache")),
    )
    op.create_index(
        op.f("ix_external_cache_expires_at"), "external_cache", ["expires_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_external_cache_expires_at"), table_name="external_cache")
    op.drop_table("external_cache")
