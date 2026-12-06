"""Add duration corrections, notes and completion timestamps."""

import sqlalchemy as sa
from alembic import op

revision = "20261206_0004"
down_revision = "20261206_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("completed_at", sa.DateTime(timezone=True)))
    op.add_column("task_time_entries", sa.Column("source", sa.String(8), nullable=False, server_default="TIMED"))
    op.add_column("task_time_entries", sa.Column("corrected_seconds", sa.Integer()))
    op.add_column("task_time_entries", sa.Column("note", sa.String(500)))


def downgrade() -> None:
    op.drop_column("task_time_entries", "note")
    op.drop_column("task_time_entries", "corrected_seconds")
    op.drop_column("task_time_entries", "source")
    op.drop_column("tasks", "completed_at")
