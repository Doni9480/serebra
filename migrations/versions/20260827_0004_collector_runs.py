"""Persist collector execution history and health metrics.

Revision ID: 20260827_0004
Revises: 20260827_0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260827_0004"
down_revision: str | None = "20260827_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    table_exists = inspector.has_table("collector_runs")
    if not table_exists:
        op.create_table(
            "collector_runs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("collector", sa.String(length=80), nullable=False),
            sa.Column("source_url", sa.String(length=1000), nullable=True),
            sa.Column(
                "company_id",
                sa.Integer(),
                sa.ForeignKey("companies.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("triggered_by", sa.String(length=40), nullable=False),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("duration_ms", sa.Integer(), nullable=True),
            sa.Column("parameters", sa.JSON(), nullable=False),
            sa.Column("metrics", sa.JSON(), nullable=False),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    existing_indexes = (
        {item["name"] for item in inspector.get_indexes("collector_runs")}
        if table_exists
        else set()
    )
    indexes = {
        "ix_collector_runs_collector": ["collector"],
        "ix_collector_runs_company_id": ["company_id"],
        "ix_collector_runs_status": ["status"],
        "ix_collector_runs_collector_started": ["collector", "started_at"],
        "ix_collector_runs_status_started": ["status", "started_at"],
    }
    for name, columns in indexes.items():
        if name not in existing_indexes:
            op.create_index(name, "collector_runs", columns)


def downgrade() -> None:
    op.drop_index("ix_collector_runs_status_started", table_name="collector_runs")
    op.drop_index("ix_collector_runs_collector_started", table_name="collector_runs")
    op.drop_index("ix_collector_runs_status", table_name="collector_runs")
    op.drop_index("ix_collector_runs_company_id", table_name="collector_runs")
    op.drop_index("ix_collector_runs_collector", table_name="collector_runs")
    op.drop_table("collector_runs")
