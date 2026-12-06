"""Validated request and response schemas."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models import TaskPriority, TaskSource, TaskStatus


def normalize_email(value: str) -> str:
    return value.strip().casefold()


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(StrictRequest):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Name must not be blank.")
        return stripped

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email_input(cls, value: object) -> object:
        return normalize_email(value) if isinstance(value, str) else value


class LoginRequest(StrictRequest):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email_input(cls, value: object) -> object:
        return normalize_email(value) if isinstance(value, str) else value


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: EmailStr
    created_at: datetime
    updated_at: datetime


def normalize_due_at(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Due date and time must include a UTC offset.")
    return value.astimezone(UTC)


class TaskCreateRequest(StrictRequest):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    due_at: datetime | None = None
    estimated_minutes: int = Field(ge=1, le=1440)
    priority: TaskPriority = TaskPriority.MEDIUM
    status: TaskStatus = TaskStatus.TODO

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Title must not be blank.")
        return stripped

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("due_at")
    @classmethod
    def require_due_at_offset(cls, value: datetime | None) -> datetime | None:
        return normalize_due_at(value)


class TaskUpdateRequest(StrictRequest):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    due_at: datetime | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=1440)
    priority: TaskPriority | None = None
    status: TaskStatus | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Title must not be blank.")
        return stripped

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("due_at")
    @classmethod
    def require_due_at_offset(cls, value: datetime | None) -> datetime | None:
        return normalize_due_at(value)

    @model_validator(mode="after")
    def require_change(self) -> "TaskUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one editable field is required.")
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("Title cannot be null.")
        return self


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: str | None
    due_at: datetime | None
    estimated_minutes: int
    priority: TaskPriority
    status: TaskStatus
    source: TaskSource
    created_at: datetime
    updated_at: datetime

    tracked_seconds: int
    active_timer_id: str | None
    active_timer_started_at: datetime | None
    completed_at: datetime | None

    @field_validator("due_at", "created_at", "updated_at", "active_timer_started_at", "completed_at", mode="before")
    @classmethod
    def attach_utc_to_sqlite_datetimes(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


class TaskTimerRequest(StrictRequest):
    entry_id: UUID


class TimeEntryUpdate(StrictRequest):
    duration_seconds: int | None = Field(default=None, strict=True, ge=0, le=86400)
    note: str | None = Field(default=None, max_length=500)


class ManualTimeEntry(TimeEntryUpdate):
    entry_id: UUID
    duration_seconds: int = Field(strict=True, ge=1, le=86400)


class TimeEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source: Literal["TIMED", "MANUAL"]
    started_at: datetime
    stopped_at: datetime | None
    duration_seconds: int | None
    corrected_seconds: int | None
    note: str | None

    @field_validator("started_at", "stopped_at", mode="before")
    @classmethod
    def attach_utc(cls, value: datetime | None) -> datetime | None:
        return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


class TaskListResponse(BaseModel):
    items: list[TaskResponse]
    total: int
    limit: int
    offset: int


class AIExtractionRequest(StrictRequest):
    note: str = Field(min_length=1, max_length=5000)

    @field_validator("note")
    @classmethod
    def strip_note(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Note must not be blank.")
        return stripped


class AIProviderSuggestion(StrictRequest):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    estimated_minutes: int = Field(ge=1, le=1440)
    priority: TaskPriority
    due_at: datetime | None = None
    priority_explanation: str = Field(min_length=1, max_length=500)
    confidence: float | None = Field(default=None, ge=0, le=1)

    @field_validator("title", "priority_explanation")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Value must not be blank.")
        return stripped

    @field_validator("description")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @field_validator("due_at")
    @classmethod
    def require_due_at_offset(cls, value: datetime | None) -> datetime | None:
        return normalize_due_at(value)


class AIProviderOutput(StrictRequest):
    suggestions: list[AIProviderSuggestion] = Field(min_length=1, max_length=20)


class AITaskSuggestion(AIProviderSuggestion):
    id: str


class AIExtractionResponse(BaseModel):
    suggestions: list[AITaskSuggestion]
    provider: str


class PlanningPreferencesRequest(StrictRequest):
    available_weekdays: list[int] = Field(min_length=1, max_length=7)
    daily_start_time: time
    daily_end_time: time
    daily_capacity_minutes: int = Field(ge=1, le=1440)
    timezone: str = Field(min_length=1, max_length=64)

    @field_validator("daily_start_time", "daily_end_time")
    @classmethod
    def require_local_wall_time(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("Daily working times must not include a UTC offset.")
        if value.second or value.microsecond:
            raise ValueError("Daily working times must use whole minutes.")
        return value

    @field_validator("available_weekdays")
    @classmethod
    def validate_weekdays(cls, value: list[int]) -> list[int]:
        if any(day < 0 or day > 6 for day in value):
            raise ValueError("Weekdays must be integers from 0 (Monday) through 6 (Sunday).")
        if len(set(value)) != len(value):
            raise ValueError("Weekdays must be unique.")
        return sorted(value)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        stripped = value.strip()
        try:
            ZoneInfo(stripped)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Timezone must be a valid IANA identifier.") from exc
        return stripped

    @model_validator(mode="after")
    def validate_working_window(self) -> "PlanningPreferencesRequest":
        start_minutes = self.daily_start_time.hour * 60 + self.daily_start_time.minute
        end_minutes = self.daily_end_time.hour * 60 + self.daily_end_time.minute
        if start_minutes >= end_minutes:
            raise ValueError("Daily start time must be earlier than end time.")
        if self.daily_capacity_minutes > end_minutes - start_minutes:
            raise ValueError("Daily capacity cannot exceed the working-time window.")
        return self


class PlanningPreferencesResponse(PlanningPreferencesRequest):
    created_at: datetime | None
    updated_at: datetime | None
    is_default: bool

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def attach_utc(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


class PlanningRangeRequest(StrictRequest):
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def validate_range(self) -> "PlanningRangeRequest":
        if self.start_date is None and self.end_date is not None:
            raise ValueError("start_date is required when end_date is supplied.")
        if self.start_date is not None and self.end_date is not None:
            if self.end_date < self.start_date:
                raise ValueError("end_date must not be before start_date.")
            if self.end_date - self.start_date > timedelta(days=30):
                raise ValueError("Planning range cannot exceed 31 days.")
        return self


class ProposedScheduleSlot(BaseModel):
    task_id: str
    title: str
    start_at: datetime
    end_at: datetime
    position: int
    priority: TaskPriority
    due_at: datetime | None
    overdue: bool


class UnscheduledTaskResponse(BaseModel):
    task_id: str
    title: str
    reason_code: str
    message: str
    overdue: bool


class PlanningPreviewResponse(BaseModel):
    proposal_token: str
    start_date: date
    end_date: date
    timezone: str
    break_minutes: int
    slots: list[ProposedScheduleSlot]
    unscheduled: list[UnscheduledTaskResponse]


class ConfirmedSlotRequest(StrictRequest):
    task_id: str
    start_at: datetime
    end_at: datetime
    position: int = Field(ge=0)

    @field_validator("task_id")
    @classmethod
    def validate_task_id(cls, value: str) -> str:
        try:
            UUID(value)
        except ValueError as exc:
            raise ValueError("task_id must be a UUID.") from exc
        return value

    @field_validator("start_at", "end_at")
    @classmethod
    def require_offset(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Schedule timestamps must include a UTC offset.")
        return value.astimezone(UTC)


class PlanningConfirmRequest(StrictRequest):
    proposal_token: str = Field(min_length=20, max_length=12000)
    start_date: date
    end_date: date
    slots: list[ConfirmedSlotRequest] = Field(max_length=100)

    @model_validator(mode="after")
    def validate_range(self) -> "PlanningConfirmRequest":
        if self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date.")
        if self.end_date - self.start_date > timedelta(days=30):
            raise ValueError("Planning range cannot exceed 31 days.")
        if len({slot.task_id for slot in self.slots}) != len(self.slots):
            raise ValueError("A task can appear only once in a schedule.")
        if len({slot.position for slot in self.slots}) != len(self.slots):
            raise ValueError("Schedule positions must be unique.")
        return self


class ConfirmedScheduleItemResponse(BaseModel):
    task_id: str
    title: str
    start_at: datetime
    end_at: datetime
    position: int

    @field_validator("start_at", "end_at", mode="before")
    @classmethod
    def attach_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class ConfirmedScheduleResponse(BaseModel):
    id: str
    start_date: date
    end_date: date
    status: str
    created_at: datetime
    timezone: str
    items: list[ConfirmedScheduleItemResponse]

    @field_validator("created_at", mode="before")
    @classmethod
    def attach_created_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value
