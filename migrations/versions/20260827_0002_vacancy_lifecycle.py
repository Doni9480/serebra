"""Track vacancy lifecycle across collector snapshots.

Revision ID: 20260827_0002
Revises: 20260826_0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260827_0002"
down_revision: str | None = "20260826_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "vacancies",
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
    )
    op.add_column(
        "vacancies",
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "vacancies",
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "vacancies",
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        "UPDATE vacancies "
        "SET first_seen_at = created_at, last_seen_at = updated_at "
        "WHERE first_seen_at IS NULL OR last_seen_at IS NULL"
    )
    with op.batch_alter_table("vacancies") as batch_op:
        batch_op.alter_column(
            "first_seen_at", existing_type=sa.DateTime(timezone=True), nullable=False
        )
        batch_op.alter_column(
            "last_seen_at", existing_type=sa.DateTime(timezone=True), nullable=False
        )

    op.create_index("ix_vacancies_status", "vacancies", ["status"])
    op.create_index("ix_vacancies_closed_at", "vacancies", ["closed_at"])
    op.create_index("ix_vacancies_company_status", "vacancies", ["company_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_vacancies_company_status", table_name="vacancies")
    op.drop_index("ix_vacancies_closed_at", table_name="vacancies")
    op.drop_index("ix_vacancies_status", table_name="vacancies")
    with op.batch_alter_table("vacancies") as batch_op:
        batch_op.drop_column("closed_at")
        batch_op.drop_column("last_seen_at")
        batch_op.drop_column("first_seen_at")
        batch_op.drop_column("status")
