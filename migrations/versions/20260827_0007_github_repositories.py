"""Store normalized public GitHub repositories.

Revision ID: 20260827_0007
Revises: 20260827_0006
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260827_0007"
down_revision: str | None = "20260827_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    table_exists = inspector.has_table("github_repositories")
    if not table_exists:
        op.create_table(
            "github_repositories",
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
            sa.Column("github_id", sa.BigInteger(), nullable=False),
            sa.Column("organization", sa.String(length=100), nullable=False),
            sa.Column("name", sa.String(length=200), nullable=False),
            sa.Column("full_name", sa.String(length=300), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("html_url", sa.String(length=1000), nullable=False),
            sa.Column("default_branch", sa.String(length=200), nullable=True),
            sa.Column("primary_language", sa.String(length=100), nullable=True),
            sa.Column("languages", sa.JSON(), nullable=False),
            sa.Column("topics", sa.JSON(), nullable=False),
            sa.Column("stars", sa.Integer(), nullable=False),
            sa.Column("forks", sa.Integer(), nullable=False),
            sa.Column("open_issues", sa.Integer(), nullable=False),
            sa.Column("is_fork", sa.Boolean(), nullable=False),
            sa.Column("is_archived", sa.Boolean(), nullable=False),
            sa.Column("license_spdx", sa.String(length=80), nullable=True),
            sa.Column("repository_created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("repository_updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("pushed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    existing_indexes = (
        {item["name"] for item in inspector.get_indexes("github_repositories")}
        if table_exists
        else set()
    )
    indexes = {
        "ix_github_repositories_company_created": (
            ["company_id", "repository_created_at"],
            False,
        ),
        "ix_github_repositories_company_id": (["company_id"], False),
        "ix_github_repositories_company_status": (["company_id", "status"], False),
        "ix_github_repositories_github_id": (["github_id"], True),
        "ix_github_repositories_organization": (["organization"], False),
        "ix_github_repositories_primary_language": (["primary_language"], False),
        "ix_github_repositories_pushed_at": (["pushed_at"], False),
        "ix_github_repositories_repository_created_at": (["repository_created_at"], False),
        "ix_github_repositories_status": (["status"], False),
    }
    for name, (columns, unique) in indexes.items():
        if name not in existing_indexes:
            op.create_index(name, "github_repositories", columns, unique=unique)


def downgrade() -> None:
    op.drop_table("github_repositories")
