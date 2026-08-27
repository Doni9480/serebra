"""Store sourced, effective-dated exchange rates.

Revision ID: 20260827_0005
Revises: 20260827_0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260827_0005"
down_revision: str | None = "20260827_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    table_exists = inspector.has_table("exchange_rates")
    if not table_exists:
        op.create_table(
            "exchange_rates",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("base_currency", sa.String(length=3), nullable=False),
            sa.Column("quote_currency", sa.String(length=3), nullable=False),
            sa.Column("rate", sa.Numeric(precision=20, scale=8), nullable=False),
            sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("source", sa.String(length=160), nullable=False),
            sa.Column("source_url", sa.String(length=1000), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint(
                "base_currency",
                "quote_currency",
                "effective_at",
                "source",
            ),
        )

    existing_indexes = (
        {item["name"] for item in inspector.get_indexes("exchange_rates")}
        if table_exists
        else set()
    )
    indexes = {
        "ix_exchange_rates_base_currency": ["base_currency"],
        "ix_exchange_rates_quote_currency": ["quote_currency"],
        "ix_exchange_rates_effective_at": ["effective_at"],
        "ix_exchange_rates_pair_effective": [
            "base_currency",
            "quote_currency",
            "effective_at",
        ],
    }
    for name, columns in indexes.items():
        if name not in existing_indexes:
            op.create_index(name, "exchange_rates", columns)


def downgrade() -> None:
    op.drop_index("ix_exchange_rates_pair_effective", table_name="exchange_rates")
    op.drop_index("ix_exchange_rates_effective_at", table_name="exchange_rates")
    op.drop_index("ix_exchange_rates_quote_currency", table_name="exchange_rates")
    op.drop_index("ix_exchange_rates_base_currency", table_name="exchange_rates")
    op.drop_table("exchange_rates")
