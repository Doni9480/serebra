"""Store the canonical full vacancy card alongside the feed permalink.

Revision ID: 20260827_0003
Revises: 20260827_0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260827_0003"
down_revision: str | None = "20260827_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "vacancies",
        sa.Column("details_url", sa.String(length=1000), nullable=True),
    )


def downgrade() -> None:
    with op.batch_alter_table("vacancies") as batch_op:
        batch_op.drop_column("details_url")
