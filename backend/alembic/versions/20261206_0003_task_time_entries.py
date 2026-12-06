"""Store task timer sessions."""

import sqlalchemy as sa
from alembic import op

revision = "20261206_0003"
down_revision = "20261129_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "task_time_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("task_id", sa.String(36), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("stopped_at", sa.DateTime(timezone=True)),
        sa.Column("duration_seconds", sa.Integer()),
        sa.Column("estimate_minutes", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "(stopped_at IS NULL AND duration_seconds IS NULL) OR "
            "(stopped_at IS NOT NULL AND stopped_at >= started_at AND "
            "duration_seconds IS NOT NULL AND duration_seconds >= 0)",
            name="ck_task_time_entries_state",
        ),
    )
    op.create_index("ix_task_time_entries_task", "task_time_entries", ["task_id"])
    active = sa.text("stopped_at IS NULL")
    op.create_index("uq_task_time_entries_active_user", "task_time_entries", ["user_id"],
                    unique=True, sqlite_where=active, postgresql_where=active)


def downgrade() -> None:
    op.drop_table("task_time_entries")
