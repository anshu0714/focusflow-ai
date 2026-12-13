"""Persist frozen pilot artifacts per account."""

import sqlalchemy as sa
from alembic import op

revision = "20261213_0005"
down_revision = "20261206_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pilot_runs",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("participant", sa.String(32), nullable=False),
        sa.Column("training", sa.JSON(), nullable=False),
        sa.Column("workload", sa.JSON()),
        sa.Column("testing", sa.JSON()),
    )


def downgrade() -> None:
    op.drop_table("pilot_runs")
