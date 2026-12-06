"""Authenticated task CRUD endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.dependencies import CsrfProtectedSession, CurrentUser, DatabaseSession
from app.errors import ApiError
from app.models import Task, TaskPriority, TaskSource, TaskStatus, TaskTimeEntry, User, utc_now
from app.schemas import (
    ManualTimeEntry, TaskCreateRequest, TaskListResponse, TaskResponse,
    TaskTimerRequest, TaskUpdateRequest, TimeEntryResponse, TimeEntryUpdate,
)
from app.scheduling import aware_utc


router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def get_owned_task(db: Session, task_id: str, user_id: str) -> Task:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
    if task is None:
        raise ApiError(404, "task_not_found", "Task not found.")
    return task


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreateRequest,
    auth_session: CsrfProtectedSession,
    db: DatabaseSession,
) -> Task:
    task = Task(
        user_id=auth_session.user_id,
        title=payload.title,
        description=payload.description,
        due_at=payload.due_at,
        estimated_minutes=payload.estimated_minutes,
        priority=payload.priority.value,
        status=payload.status.value,
        source=TaskSource.MANUAL.value,
        completed_at=utc_now() if payload.status == TaskStatus.COMPLETED else None,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@router.get("", response_model=TaskListResponse)
def list_tasks(
    user: CurrentUser,
    db: DatabaseSession,
    task_status: Annotated[TaskStatus | None, Query(alias="status")] = None,
    priority: TaskPriority | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TaskListResponse:
    filters = [Task.user_id == user.id]
    if task_status is not None:
        filters.append(Task.status == task_status.value)
    if priority is not None:
        filters.append(Task.priority == priority.value)

    total = db.scalar(select(func.count()).select_from(Task).where(*filters)) or 0
    tasks = db.scalars(
        select(Task)
        .where(*filters)
        .order_by(Task.created_at.desc(), Task.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return TaskListResponse(items=list(tasks), total=total, limit=limit, offset=offset)


@router.get("/{task_id}", response_model=TaskResponse)
def retrieve_task(task_id: str, user: CurrentUser, db: DatabaseSession) -> Task:
    return get_owned_task(db, task_id, user.id)


@router.patch("/{task_id}", response_model=TaskResponse)
def update_task(
    task_id: str,
    payload: TaskUpdateRequest,
    auth_session: CsrfProtectedSession,
    db: DatabaseSession,
) -> Task:
    changes = payload.model_dump(exclude_unset=True)
    if "status" in changes:
        lock_timer_writes(db, auth_session.user_id)
    task = get_owned_task(db, task_id, auth_session.user_id)
    if "status" in changes and changes["status"] != task.status:
        task.completed_at = utc_now() if changes["status"] == TaskStatus.COMPLETED else None
    if changes.get("status") == TaskStatus.COMPLETED and task.active_timer_id:
        entry = db.get(TaskTimeEntry, task.active_timer_id)
        if entry is not None:
            stop_entry(entry)
    for field, value in changes.items():
        if isinstance(value, (TaskPriority, TaskStatus)):
            value = value.value
        setattr(task, field, value)
    task.updated_at = utc_now()
    db.commit()
    db.refresh(task)
    return task


def lock_timer_writes(db: Session, user_id: str) -> None:
    # Acquire a write lock before checking timer state. Completion uses the same lock.
    db.execute(update(User).where(User.id == user_id).values(updated_at=User.updated_at))


def stop_entry(entry: TaskTimeEntry) -> None:
    started_at = aware_utc(entry.started_at)
    entry.stopped_at = max(utc_now(), started_at)
    entry.duration_seconds = int((entry.stopped_at - started_at).total_seconds())


@router.post("/{task_id}/timer/start", response_model=TaskResponse)
def start_timer(task_id: str, payload: TaskTimerRequest, auth_session: CsrfProtectedSession, db: DatabaseSession) -> Task:
    user_id = auth_session.user_id
    lock_timer_writes(db, user_id)
    task = get_owned_task(db, task_id, user_id)
    entry_id = str(payload.entry_id)
    previous = db.get(TaskTimeEntry, entry_id)
    if previous is not None and previous.user_id == user_id and previous.task_id == task.id and previous.source == "TIMED":
        return task
    if task.status == TaskStatus.COMPLETED:
        raise ApiError(409, "task_completed", "Reopen this task before starting its timer.")
    active = db.scalar(select(TaskTimeEntry.id).where(TaskTimeEntry.user_id == user_id, TaskTimeEntry.stopped_at.is_(None)))
    if active is not None:
        raise ApiError(409, "timer_already_running", "Stop your active task timer before starting another.")
    db.add(TaskTimeEntry(id=entry_id, task_id=task.id, user_id=user_id,
                         started_at=utc_now(), estimate_minutes=task.estimated_minutes))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "timer_conflict", "The timer could not be started. Refresh your tasks and try again.") from exc
    db.refresh(task)
    return task


@router.post("/{task_id}/timer/stop", response_model=TaskResponse)
def stop_timer(task_id: str, payload: TaskTimerRequest, auth_session: CsrfProtectedSession, db: DatabaseSession) -> Task:
    user_id = auth_session.user_id
    lock_timer_writes(db, user_id)
    task = get_owned_task(db, task_id, user_id)
    entry = db.scalar(select(TaskTimeEntry).where(
        TaskTimeEntry.id == str(payload.entry_id), TaskTimeEntry.task_id == task.id, TaskTimeEntry.user_id == user_id,
    ))
    if entry is None:
        raise ApiError(404, "timer_not_found", "Timer entry not found.")
    if entry.stopped_at is None:
        stop_entry(entry)
    db.commit()
    db.refresh(task)
    return task


@router.get("/{task_id}/time-entries", response_model=list[TimeEntryResponse])
def list_time_entries(
    task_id: str, user: CurrentUser, db: DatabaseSession,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[TaskTimeEntry]:
    task = get_owned_task(db, task_id, user.id)
    return list(db.scalars(
        select(TaskTimeEntry).where(TaskTimeEntry.task_id == task.id, TaskTimeEntry.user_id == user.id)
        .order_by(TaskTimeEntry.started_at.desc(), TaskTimeEntry.id.desc()).offset(offset).limit(20)
    ))


@router.post("/{task_id}/time-entries", response_model=TaskResponse)
def add_time_entry(
    task_id: str, payload: ManualTimeEntry, auth_session: CsrfProtectedSession, db: DatabaseSession,
) -> Task:
    user_id = auth_session.user_id
    lock_timer_writes(db, user_id)
    task = get_owned_task(db, task_id, user_id)
    entry_id = str(payload.entry_id)
    existing = db.get(TaskTimeEntry, entry_id)
    if existing is not None:
        if existing.task_id == task.id and existing.user_id == user_id and existing.source == "MANUAL":
            return task
        raise ApiError(409, "time_entry_conflict", "This time entry could not be saved.")
    now = utc_now()
    db.add(TaskTimeEntry(
        id=entry_id, user_id=user_id, task_id=task.id, source="MANUAL", started_at=now,
        stopped_at=now, duration_seconds=payload.duration_seconds, estimate_minutes=task.estimated_minutes,
        note=(payload.note or "").strip() or None,
    ))
    db.commit()
    db.refresh(task)
    return task


@router.patch("/{task_id}/time-entries/{entry_id}", response_model=TaskResponse)
def correct_time_entry(
    task_id: str, entry_id: UUID, payload: TimeEntryUpdate,
    auth_session: CsrfProtectedSession, db: DatabaseSession,
) -> Task:
    user_id = auth_session.user_id
    lock_timer_writes(db, user_id)
    task = get_owned_task(db, task_id, user_id)
    entry = db.scalar(select(TaskTimeEntry).where(
        TaskTimeEntry.id == str(entry_id), TaskTimeEntry.task_id == task.id, TaskTimeEntry.user_id == user_id,
    ))
    if entry is None:
        raise ApiError(404, "timer_not_found", "Time entry not found.")
    if entry.stopped_at is None:
        raise ApiError(409, "timer_running", "Stop the timer before editing this entry.")
    if "duration_seconds" in payload.model_fields_set:
        entry.corrected_seconds = (
            payload.duration_seconds if payload.duration_seconds != entry.duration_seconds else None
        )
    if "note" in payload.model_fields_set:
        entry.note = (payload.note or "").strip() or None
    db.commit()
    db.refresh(task)
    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: str,
    auth_session: CsrfProtectedSession,
    db: DatabaseSession,
) -> Response:
    task = get_owned_task(db, task_id, auth_session.user_id)
    db.delete(task)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
