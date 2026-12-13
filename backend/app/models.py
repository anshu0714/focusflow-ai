"""Database models for users and opaque authentication sessions."""

from datetime import UTC, date, datetime, time
from enum import Enum
from uuid import uuid4

from sqlalchemy import JSON, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Time, UniqueConstraint, func, select, text
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_uuid() -> str:
    return str(uuid4())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 120", name="ck_users_name_length"),
        CheckConstraint("length(email) BETWEEN 3 AND 320", name="ck_users_email_length"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    tasks: Mapped[list["Task"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    planning_preferences: Mapped["PlanningPreferences | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    schedules: Mapped[list["Schedule"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        Index("ix_auth_sessions_user_id", "user_id"),
        Index("ix_auth_sessions_expires_at", "expires_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    csrf_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    user: Mapped[User] = relationship(back_populates="sessions")


class TaskPriority(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class TaskStatus(str, Enum):
    TODO = "TODO"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"


class TaskSource(str, Enum):
    MANUAL = "MANUAL"
    AI_SUGGESTION = "AI_SUGGESTION"


class PilotRun(Base):
    __tablename__ = "pilot_runs"

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    participant: Mapped[str] = mapped_column(String(32), nullable=False)
    training: Mapped[dict] = mapped_column(JSON, nullable=False)
    workload: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    testing: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))


class TaskTimeEntry(Base):
    __tablename__ = "task_time_entries"
    __table_args__ = (
        CheckConstraint(
            "(stopped_at IS NULL AND duration_seconds IS NULL) OR "
            "(stopped_at IS NOT NULL AND stopped_at >= started_at AND "
            "duration_seconds IS NOT NULL AND duration_seconds >= 0)",
            name="ck_task_time_entries_state",
        ),
        Index("ix_task_time_entries_task", "task_id"),
        Index("uq_task_time_entries_active_user", "user_id", unique=True,
              sqlite_where=text("stopped_at IS NULL"), postgresql_where=text("stopped_at IS NULL")),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_id: Mapped[str] = mapped_column(String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    estimate_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String(8), nullable=False, server_default="TIMED")
    corrected_seconds: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String(500))


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("length(title) BETWEEN 1 AND 200", name="ck_tasks_title_length"),
        CheckConstraint(
            "description IS NULL OR length(description) <= 2000",
            name="ck_tasks_description_length",
        ),
        CheckConstraint(
            "estimated_minutes BETWEEN 1 AND 1440",
            name="ck_tasks_estimated_minutes_range",
        ),
        CheckConstraint("priority IN ('LOW', 'MEDIUM', 'HIGH')", name="ck_tasks_priority"),
        CheckConstraint(
            "status IN ('TODO', 'IN_PROGRESS', 'COMPLETED')",
            name="ck_tasks_status",
        ),
        CheckConstraint(
            "source IN ('MANUAL', 'AI_SUGGESTION')",
            name="ck_tasks_source",
        ),
        Index("ix_tasks_user_status", "user_id", "status"),
        Index("ix_tasks_user_priority", "user_id", "priority"),
        Index("ix_tasks_user_due_at", "user_id", "due_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    user: Mapped[User] = relationship(back_populates="tasks")
    schedule_items: Mapped[list["ScheduleItem"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", passive_deletes=True
    )


    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tracked_seconds: Mapped[int] = column_property(
        select(func.coalesce(func.sum(func.coalesce(TaskTimeEntry.corrected_seconds, TaskTimeEntry.duration_seconds)), 0))
        .where(TaskTimeEntry.task_id == id).correlate_except(TaskTimeEntry).scalar_subquery()
    )
    active_timer_id: Mapped[str | None] = column_property(
        select(TaskTimeEntry.id).where(TaskTimeEntry.task_id == id, TaskTimeEntry.stopped_at.is_(None))
        .correlate_except(TaskTimeEntry).scalar_subquery()
    )
    active_timer_started_at: Mapped[datetime | None] = column_property(
        select(TaskTimeEntry.started_at).where(TaskTimeEntry.task_id == id, TaskTimeEntry.stopped_at.is_(None))
        .correlate_except(TaskTimeEntry).scalar_subquery()
    )


class PlanningPreferences(Base):
    __tablename__ = "planning_preferences"
    __table_args__ = (
        CheckConstraint("daily_capacity_minutes BETWEEN 1 AND 1440", name="ck_planning_capacity"),
    )

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    available_weekdays: Mapped[str] = mapped_column(String(13), nullable=False)
    daily_start_time: Mapped[time] = mapped_column(Time(), nullable=False)
    daily_end_time: Mapped[time] = mapped_column(Time(), nullable=False)
    daily_capacity_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    user: Mapped[User] = relationship(back_populates="planning_preferences")


class Schedule(Base):
    __tablename__ = "schedules"
    __table_args__ = (
        CheckConstraint("status = 'CONFIRMED'", name="ck_schedules_status"),
        CheckConstraint("start_date <= end_date", name="ck_schedules_date_range"),
        Index("ix_schedules_user_created", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    confirmation_key: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    start_date: Mapped[date] = mapped_column(Date(), nullable=False)
    end_date: Mapped[date] = mapped_column(Date(), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="CONFIRMED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    user: Mapped[User] = relationship(back_populates="schedules")
    items: Mapped[list["ScheduleItem"]] = relationship(
        back_populates="schedule",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ScheduleItem.position",
    )


class ScheduleItem(Base):
    __tablename__ = "schedule_items"
    __table_args__ = (
        UniqueConstraint("schedule_id", "task_id", name="uq_schedule_items_task"),
        UniqueConstraint("schedule_id", "position", name="uq_schedule_items_position"),
        CheckConstraint("end_at > start_at", name="ck_schedule_items_time_order"),
        CheckConstraint("position >= 0", name="ck_schedule_items_position"),
        Index("ix_schedule_items_schedule_start", "schedule_id", "start_at"),
        Index("ix_schedule_items_task_id", "task_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    schedule_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("schedules.id", ondelete="CASCADE"), nullable=False
    )
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    schedule: Mapped[Schedule] = relationship(back_populates="items")
    task: Mapped[Task] = relationship(back_populates="schedule_items")
