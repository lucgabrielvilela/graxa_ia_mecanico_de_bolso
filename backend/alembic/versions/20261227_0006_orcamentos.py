"""Orçamentos conferidos pelos usuários e os itens: a base de preço por cidade.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "budgets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("city_key", sa.String(length=80), nullable=False),
        sa.Column("city", sa.String(length=80), nullable=False),
        sa.Column("shop", sa.String(length=120), nullable=True),
        sa.Column("budget_date", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_budgets_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_budgets")),
    )
    op.create_index(op.f("ix_budgets_city_key"), "budgets", ["city_key"], unique=False)
    op.create_index(op.f("ix_budgets_user_id"), "budgets", ["user_id"], unique=False)
    op.create_table(
        "budget_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("budget_id", sa.Uuid(), nullable=False),
        sa.Column("description", sa.String(length=120), nullable=False),
        sa.Column("item_key", sa.String(length=60), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=10, scale=2, asdecimal=False), nullable=False),
        sa.Column("total", sa.Numeric(precision=12, scale=2, asdecimal=False), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=12, scale=2, asdecimal=False), nullable=False),
        sa.CheckConstraint(
            "kind IN ('peca', 'mao_de_obra', 'outro')", name=op.f("ck_budget_items_kind_valid")
        ),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_budget_items_quantity_positive")),
        sa.CheckConstraint("total >= 0", name=op.f("ck_budget_items_total_non_negative")),
        sa.ForeignKeyConstraint(
            ["budget_id"],
            ["budgets.id"],
            name=op.f("fk_budget_items_budget_id_budgets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_budget_items")),
    )
    op.create_index(op.f("ix_budget_items_budget_id"), "budget_items", ["budget_id"], unique=False)
    op.create_index(
        "ix_budget_items_item_key_kind", "budget_items", ["item_key", "kind"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_budget_items_item_key_kind", table_name="budget_items")
    op.drop_index(op.f("ix_budget_items_budget_id"), table_name="budget_items")
    op.drop_table("budget_items")
    op.drop_index(op.f("ix_budgets_user_id"), table_name="budgets")
    op.drop_index(op.f("ix_budgets_city_key"), table_name="budgets")
    op.drop_table("budgets")
