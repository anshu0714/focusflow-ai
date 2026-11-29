"""Authenticated task CRUD endpoints."""

from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.dependencies import CsrfProtectedSession, CurrentUser, DatabaseSession
from app.errors import ApiError
from app.models import Task, TaskPriority, TaskSource, TaskStatus, User, utc_now
from app.schemas import TaskCreateRequest, TaskListResponse, TaskResponse, TaskUpdateRequest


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
    task = get_owned_task(db, task_id, auth_session.user_id)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if isinstance(value, (TaskPriority, TaskStatus)):
            value = value.value
        setattr(task, field, value)
    task.updated_at = utc_now()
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
