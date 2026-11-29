"""Create planning preferences and confirmed schedules.

Revision ID: 20261129_0002
Revises: 8035d6dbf72c
Create Date: 2026-11-29
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261129_0002"
down_revision: str | Sequence[str] | None = "8035d6dbf72c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "planning_preferences",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("available_weekdays", sa.String(length=13), nullable=False),
        sa.Column("daily_start_time", sa.Time(), nullable=False),
        sa.Column("daily_end_time", sa.Time(), nullable=False),
        sa.Column("daily_capacity_minutes", sa.Integer(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("daily_capacity_minutes BETWEEN 1 AND 1440", name="ck_planning_capacity"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "schedules",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("confirmation_key", sa.String(length=36), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("start_date <= end_date", name="ck_schedules_date_range"),
        sa.CheckConstraint("status = 'CONFIRMED'", name="ck_schedules_status"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("confirmation_key"),
    )
    op.create_index("ix_schedules_user_created", "schedules", ["user_id", "created_at"], unique=False)
    op.create_table(
        "schedule_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("schedule_id", sa.String(length=36), nullable=False),
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint("end_at > start_at", name="ck_schedule_items_time_order"),
        sa.CheckConstraint("position >= 0", name="ck_schedule_items_position"),
        sa.ForeignKeyConstraint(["schedule_id"], ["schedules.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("schedule_id", "position", name="uq_schedule_items_position"),
        sa.UniqueConstraint("schedule_id", "task_id", name="uq_schedule_items_task"),
    )
    op.create_index("ix_schedule_items_schedule_start", "schedule_items", ["schedule_id", "start_at"], unique=False)
    op.create_index("ix_schedule_items_task_id", "schedule_items", ["task_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_schedule_items_task_id", table_name="schedule_items")
    op.drop_index("ix_schedule_items_schedule_start", table_name="schedule_items")
    op.drop_table("schedule_items")
    op.drop_index("ix_schedules_user_created", table_name="schedules")
    op.drop_table("schedules")
    op.drop_table("planning_preferences")
