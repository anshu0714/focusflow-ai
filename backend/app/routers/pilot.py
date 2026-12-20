"""Freeze account-owned research artifacts for the offline replay."""

from dataclasses import asdict
from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Response
from fastapi.encoders import jsonable_encoder
from pydantic import Field, model_validator
from sqlalchemy import DateTime, String, bindparam, select, text
from sqlalchemy.orm import Session

from app.dependencies import CsrfProtectedSession, CurrentUser, DatabaseSession
from app.errors import ApiError
from app.models import PilotRun, PlanningPreferences, Task, TaskTimeEntry, utc_now
from app.routers.planning import settings_from_model
from app.routers.tasks import lock_timer_writes
from app.schemas import StrictRequest
from app.scheduling import aware_utc

router = APIRouter(prefix="/api/pilot", tags=["pilot"])
MAX_TRAINING_ROWS = 1000


class TrainingRequest(StrictRequest):
    participant: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")


class WorkloadRequest(StrictRequest):
    start_date: date
    end_date: date
    task_ids: list[UUID] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_workload(self):
        if not 0 <= (self.end_date - self.start_date).days < 31:
            raise ValueError("Use an inclusive planning range of 1–31 days.")
        if len(set(self.task_ids)) != len(self.task_ids):
            raise ValueError("Select each task once.")
        return self


def snapshot(db: Session, user_id: str, participant: str, now: datetime, task_ids: tuple[str, ...] = ()) -> dict:
    # Match the offline exporter: positive, closed, unadjusted timer-only effort.
    task_filter = "AND t.id IN :tasks" if task_ids else ""
    query = text(f"""
        WITH entries AS (
            SELECT e.*, ROW_NUMBER() OVER (
                PARTITION BY e.task_id ORDER BY e.started_at, e.id
            ) AS position, t.completed_at
            FROM tasks t JOIN task_time_entries e ON e.task_id = t.id AND e.user_id = t.user_id
            WHERE t.user_id = :owner AND t.status = 'COMPLETED' AND t.completed_at IS NOT NULL
                {task_filter}
        )
        SELECT task_id, MIN(started_at) AS started_at, completed_at,
               MAX(CASE WHEN position = 1 THEN estimate_minutes END), SUM(duration_seconds)
        FROM entries GROUP BY task_id, completed_at
        HAVING SUM(duration_seconds) > 0 AND MIN(started_at) < completed_at
            AND SUM(CASE WHEN source != 'TIMED' OR corrected_seconds IS NOT NULL
                         OR stopped_at IS NULL OR stopped_at > completed_at THEN 1 ELSE 0 END) = 0
        ORDER BY MIN(started_at) DESC, task_id LIMIT :limit
    """)
    params = {"owner": user_id, "limit": MAX_TRAINING_ROWS}
    if task_ids:
        query = query.bindparams(bindparam("tasks", expanding=True, type_=String()))
        params["tasks"] = task_ids
    records = db.execute(query.columns(
        task_id=String(), started_at=DateTime(timezone=True), completed_at=DateTime(timezone=True)
    ), params)
    return {"captured_at": now.isoformat(), "rows": [
        {
            "participant": participant, "task": task_id,
            "started_at": aware_utc(start).isoformat(),
            "completed_at": aware_utc(end).isoformat(),
            "estimate_seconds": estimate * 60, "actual_seconds": actual,
        }
        for task_id, start, end, estimate, actual in records
        if aware_utc(end) <= now
    ]}


def state(run: PilotRun | None) -> dict:
    if run is None:
        return {"participant": None, "training": None, "workload": None, "testing": None}
    return {"participant": run.participant, "training": run.training, "workload": run.workload, "testing": run.testing}


@router.get("")
def get_pilot(user: CurrentUser, db: DatabaseSession, response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return state(db.get(PilotRun, user.id))


@router.post("/training")
def freeze_training(payload: TrainingRequest, auth: CsrfProtectedSession, db: DatabaseSession) -> dict:
    lock_timer_writes(db, auth.user_id)
    run = db.get(PilotRun, auth.user_id)
    if run is not None:
        return state(run)
    training = snapshot(db, auth.user_id, payload.participant, utc_now())
    if not training["rows"]:
        raise ApiError(409, "pilot_no_training", "Complete at least one task with positive timer-only effort first.")
    run = PilotRun(user_id=auth.user_id, participant=payload.participant, training=training)
    db.add(run)
    db.commit()
    return state(run)


@router.post("/workload")
def freeze_workload(payload: WorkloadRequest, auth: CsrfProtectedSession, db: DatabaseSession) -> dict:
    lock_timer_writes(db, auth.user_id)
    run = db.get(PilotRun, auth.user_id)
    if run is None:
        raise ApiError(409, "pilot_training_required", "Freeze training before saving a workload.")
    if run.workload is not None:
        return state(run)
    ids = [str(task_id) for task_id in payload.task_ids]
    owned = {task.id: task for task in db.scalars(select(Task).where(Task.user_id == auth.user_id, Task.id.in_(ids)))}
    if set(owned) != set(ids):
        raise ApiError(404, "task_not_found", "One or more tasks were not found.")
    prior_work = db.scalar(select(TaskTimeEntry.id).where(
        TaskTimeEntry.user_id == auth.user_id, TaskTimeEntry.task_id.in_(ids),
    ).limit(1))
    if prior_work is not None or any(task.status != "TODO" for task in owned.values()):
        raise ApiError(409, "pilot_work_already_started", "Select To do tasks with no time entries.")
    settings = settings_from_model(db.get(PlanningPreferences, auth.user_id))
    planned_at = utc_now()
    if payload.start_date < planned_at.astimezone(ZoneInfo(settings.timezone)).date():
        raise ApiError(422, "pilot_past_workload", "Choose a start date on or after today in your planning timezone.")
    run.workload = jsonable_encoder({"workloads": [{
        "id": f"{run.participant}-pilot", "participant": run.participant, "planned_at": planned_at,
        "start_date": payload.start_date, "end_date": payload.end_date, **asdict(settings),
        "tasks": [{"task": task.id, "estimated_minutes": task.estimated_minutes, "due_at": (
            aware_utc(task.due_at) if task.due_at else None), "priority": task.priority} for task in owned.values()],
    }]})
    db.commit()
    return state(run)


@router.post("/testing")
def freeze_testing(auth: CsrfProtectedSession, db: DatabaseSession) -> dict:
    lock_timer_writes(db, auth.user_id)
    run = db.get(PilotRun, auth.user_id)
    if run is None or run.workload is None:
        raise ApiError(409, "pilot_workload_required", "Save the workload before freezing testing.")
    if run.testing is not None:
        return state(run)
    case = run.workload["workloads"][0]
    planned = {task["task"]: task["estimated_minutes"] * 60 for task in case["tasks"]}
    cutoff = datetime.fromisoformat(case["planned_at"])
    testing = snapshot(db, auth.user_id, run.participant, utc_now(), tuple(planned))
    testing["rows"] = [row for row in testing["rows"] if (
        planned.get(row["task"]) == row["estimate_seconds"] and datetime.fromisoformat(row["started_at"]) > cutoff
    )]
    missing = len(planned) - len(testing["rows"])
    if missing:
        raise ApiError(409, "pilot_testing_incomplete",
                       f"{missing} planned task(s) lack completed timer-only effort with the saved estimate.")
    run.testing = testing
    db.commit()
    return state(run)
