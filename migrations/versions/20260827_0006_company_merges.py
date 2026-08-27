"""Preserve audit redirects for consolidated companies.

Revision ID: 20260827_0006
Revises: 20260827_0005
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260827_0006"
down_revision: str | None = "20260827_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    table_exists = inspector.has_table("company_merges")
    if not table_exists:
        op.create_table(
            "company_merges",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "canonical_company_id",
                sa.Integer(),
                sa.ForeignKey("companies.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("merged_company_id", sa.Integer(), nullable=False),
            sa.Column("merged_name", sa.String(length=200), nullable=False),
            sa.Column("merged_domain", sa.String(length=255), nullable=True),
            sa.Column("identity_key", sa.String(length=200), nullable=False),
            sa.Column("summary", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    existing_indexes = (
        {item["name"] for item in inspector.get_indexes("company_merges")}
        if table_exists
        else set()
    )
    indexes = {
        "ix_company_merges_canonical_company_id": (["canonical_company_id"], False),
        "ix_company_merges_identity_key": (["identity_key"], False),
        "ix_company_merges_merged_company_id": (["merged_company_id"], True),
    }
    for name, (columns, unique) in indexes.items():
        if name not in existing_indexes:
            op.create_index(name, "company_merges", columns, unique=unique)


def downgrade() -> None:
    op.drop_index("ix_company_merges_merged_company_id", table_name="company_merges")
    op.drop_index("ix_company_merges_identity_key", table_name="company_merges")
    op.drop_index("ix_company_merges_canonical_company_id", table_name="company_merges")
    op.drop_table("company_merges")
