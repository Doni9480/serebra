"""Store normalized official-site and engineering-blog publications.

Revision ID: 20260828_0008
Revises: 20260827_0007
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260828_0008"
down_revision: str | None = "20260827_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    table_exists = inspector.has_table("web_publications")
    if not table_exists:
        op.create_table(
            "web_publications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "company_id",
                sa.Integer(),
                sa.ForeignKey("companies.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "document_id",
                sa.Integer(),
                sa.ForeignKey("documents.id", ondelete="CASCADE"),
                nullable=False,
                unique=True,
            ),
            sa.Column("source_kind", sa.String(length=40), nullable=False),
            sa.Column("author", sa.String(length=300), nullable=True),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("content", sa.Text(), nullable=True),
            sa.Column("categories", sa.JSON(), nullable=False),
            sa.Column("topics", sa.JSON(), nullable=False),
            sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("date_is_inferred", sa.Boolean(), nullable=False),
            sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    existing_indexes = (
        {item["name"] for item in inspector.get_indexes("web_publications")}
        if table_exists
        else set()
    )
    indexes = {
        "ix_web_publications_company_id": (["company_id"], False),
        "ix_web_publications_company_kind": (["company_id", "source_kind"], False),
        "ix_web_publications_company_published": (["company_id", "published_at"], False),
        "ix_web_publications_published_at": (["published_at"], False),
        "ix_web_publications_source_kind": (["source_kind"], False),
    }
    for name, (columns, unique) in indexes.items():
        if name not in existing_indexes:
            op.create_index(name, "web_publications", columns, unique=unique)


def downgrade() -> None:
    op.drop_table("web_publications")
