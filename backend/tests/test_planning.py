from datetime import UTC, date, datetime, time, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.main import app
from app.models import Schedule, ScheduleItem, Task
from app.schemas import ConfirmedSlotRequest
from app.scheduling import (
    MINIMUM_BREAK_MINUTES,
    PlanningSettings,
    ScheduleValidationError,
    generate_schedule,
    validate_confirmed_slots,
)


RANGE = {"start_date": "2026-11-30", "end_date": "2026-12-06"}
PREFERENCES = {
    "available_weekdays": [0, 1, 2, 3, 4],
    "daily_start_time": "09:00:00",
    "daily_end_time": "17:00:00",
    "daily_capacity_minutes": 360,
    "timezone": "UTC",
}


def register(client: TestClient, email: str = "planner@example.com") -> None:
    response = client.post(
        "/api/auth/register",
        json={"name": "Planner", "email": email, "password": "correct horse battery staple"},
    )
    assert response.status_code == 201


def csrf_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get(settings.csrf_cookie_name)
    assert token
    return {"X-CSRF-Token": token}


def put_preferences(client: TestClient, **overrides: object):
    return client.put(
        "/api/planning/preferences",
        json={**PREFERENCES, **overrides},
        headers=csrf_headers(client),
    )


def create_task(client: TestClient, title: str, **overrides: object) -> dict:
    payload: dict[str, object] = {
        "title": title,
        "estimated_minutes": 60,
        "priority": "MEDIUM",
        "status": "TODO",
    }
    payload.update(overrides)
    response = client.post("/api/tasks", json=payload, headers=csrf_headers(client))
    assert response.status_code == 201
    return response.json()


def preview(client: TestClient, payload: dict[str, str] | None = None):
    return client.post(
        "/api/planning/preview",
        json=payload if payload is not None else RANGE,
        headers=csrf_headers(client),
    )


def confirmation_payload(preview_body: dict) -> dict:
    return {
        "proposal_token": preview_body["proposal_token"],
        "start_date": preview_body["start_date"],
        "end_date": preview_body["end_date"],
        "slots": [
            {
                "task_id": slot["task_id"],
                "start_at": slot["start_at"],
                "end_at": slot["end_at"],
                "position": slot["position"],
            }
            for slot in preview_body["slots"]
        ],
    }


def test_latest_confirmed_schedule_returns_owned_saved_times(client: TestClient) -> None:
    path = "/api/planning/confirmed/latest"
    assert client.get(path).status_code == 401
    register(client)
    assert client.get(path).json() is None
    create_task(client, "First schedule")
    first = client.post("/api/planning/confirm", json=confirmation_payload(preview(client).json()), headers=csrf_headers(client))
    assert first.status_code == 201
    task = create_task(client, "Latest schedule")
    proposal = preview(client).json()
    payload = confirmation_payload(proposal)
    payload["slots"] = [slot for slot in payload["slots"] if slot["task_id"] == task["id"]]
    latest = client.post("/api/planning/confirm", json=payload, headers=csrf_headers(client))
    assert latest.status_code == 201
    response = client.get(path)
    assert response.status_code == 200
    assert response.json() == latest.json()
    assert response.json()["items"][0]["start_at"] == payload["slots"][0]["start_at"]
    with TestClient(app) as other:
        register(other, "other-planner@example.com")
        assert other.get(path).json() is None


def test_preferences_defaults_creation_and_update(client: TestClient) -> None:
    register(client)
    default = client.get("/api/planning/preferences")
    assert default.status_code == 200
    assert default.json() | {} == {
        "available_weekdays": [0, 1, 2, 3, 4],
        "daily_start_time": "09:00:00",
        "daily_end_time": "17:00:00",
        "daily_capacity_minutes": 480,
        "timezone": "UTC",
        "created_at": None,
        "updated_at": None,
        "is_default": True,
    }

    created = put_preferences(client)
    assert created.status_code == 200
    assert created.json()["is_default"] is False
    updated = put_preferences(client, available_weekdays=[5, 6], daily_capacity_minutes=120)
    assert updated.status_code == 200
    assert updated.json()["available_weekdays"] == [5, 6]
    assert client.get("/api/planning/preferences").json()["daily_capacity_minutes"] == 120


def test_preferences_are_owned_per_user(client: TestClient) -> None:
    register(client, "first-planner@example.com")
    assert put_preferences(client, timezone="Asia/Kolkata").status_code == 200
    with TestClient(app) as second:
        register(second, "second-planner@example.com")
        assert put_preferences(second, timezone="Europe/London").status_code == 200
        assert second.get("/api/planning/preferences").json()["timezone"] == "Europe/London"
    assert client.get("/api/planning/preferences").json()["timezone"] == "Asia/Kolkata"


@pytest.mark.parametrize(
    "overrides",
    [
        {"available_weekdays": []},
        {"available_weekdays": [0, 7]},
        {"available_weekdays": [1, 1]},
        {"daily_start_time": "17:00:00", "daily_end_time": "09:00:00"},
        {"daily_capacity_minutes": 481},
        {"timezone": "Mars/Olympus"},
    ],
)
def test_invalid_preferences_are_rejected(client: TestClient, overrides: dict[str, object]) -> None:
    register(client)
    assert put_preferences(client, **overrides).status_code == 422


def model_task(
    title: str,
    *,
    minutes: int = 60,
    priority: str = "MEDIUM",
    status: str = "TODO",
    due_at: datetime | None = None,
    created_at: datetime | None = None,
) -> Task:
    return Task(
        id=str(uuid4()),
        user_id=str(uuid4()),
        title=title,
        estimated_minutes=minutes,
        priority=priority,
        status=status,
        source="MANUAL",
        due_at=due_at,
        created_at=created_at or datetime(2026, 11, 29, tzinfo=UTC),
        updated_at=datetime(2026, 11, 29, tzinfo=UTC),
    )


def engine_settings(**overrides: object) -> PlanningSettings:
    values = {
        "available_weekdays": (0, 1, 2, 3, 4),
        "daily_start_time": time(9),
        "daily_end_time": time(17),
        "daily_capacity_minutes": 480,
        "timezone": "UTC",
    }
    values.update(overrides)
    return PlanningSettings(**values)


def test_engine_enforces_hours_capacity_breaks_and_no_overlap() -> None:
    tasks = [model_task("One", minutes=120), model_task("Two", minutes=120), model_task("Three", minutes=120)]
    proposal = generate_schedule(tasks, engine_settings(daily_capacity_minutes=240), date(2026, 11, 30), date(2026, 12, 1))
    assert len(proposal.slots) == 3
    first, second, third = proposal.slots
    assert second.start_at - first.end_at == timedelta(minutes=MINIMUM_BREAK_MINUTES)
    assert third.start_at.date() > first.start_at.date()
    assert all(slot.start_at.hour >= 9 and slot.end_at.hour <= 17 for slot in proposal.slots)


def test_engine_excludes_completed_and_deduplicates_tasks() -> None:
    active = model_task("Active")
    completed = model_task("Done", status="COMPLETED")
    proposal = generate_schedule([active, active, completed], engine_settings(), date(2026, 11, 30), date(2026, 12, 1))
    assert [slot.task_id for slot in proposal.slots] == [active.id]


def test_deadlines_overdue_and_undated_ordering() -> None:
    overdue = model_task("Overdue", priority="LOW", due_at=datetime(2026, 11, 29, 12, tzinfo=UTC))
    urgent = model_task("Deadline", priority="LOW", due_at=datetime(2026, 11, 30, 12, tzinfo=UTC))
    high_undated = model_task("High undated", priority="HIGH")
    low_undated = model_task("Low undated", priority="LOW")
    proposal = generate_schedule([low_undated, high_undated, urgent, overdue], engine_settings(), date(2026, 11, 30), date(2026, 11, 30))
    assert [slot.title for slot in proposal.slots] == ["Overdue", "Deadline", "High undated", "Low undated"]
    assert proposal.slots[0].overdue is True


def test_impossible_deadline_and_duration_return_reasons() -> None:
    deadline = model_task("Too late", due_at=datetime(2026, 11, 30, 8, tzinfo=UTC))
    too_long = model_task("Too long", minutes=500)
    proposal = generate_schedule([deadline, too_long], engine_settings(), date(2026, 11, 30), date(2026, 11, 30))
    assert {item.reason_code for item in proposal.unscheduled} == {
        "DEADLINE_BEFORE_AVAILABLE_SLOT",
        "DURATION_EXCEEDS_DAILY_CAPACITY",
    }


def test_engine_output_is_deterministic() -> None:
    tasks = [model_task("B", priority="HIGH"), model_task("A", priority="HIGH")]
    first = generate_schedule(tasks, engine_settings(), date(2026, 11, 30), date(2026, 12, 2))
    second = generate_schedule(list(reversed(tasks)), engine_settings(), date(2026, 11, 30), date(2026, 12, 2))
    assert first == second


def test_preview_does_not_persist_and_confirmation_is_idempotent(
    client: TestClient, test_session_factory: sessionmaker[Session]
) -> None:
    register(client)
    put_preferences(client)
    create_task(client, "Plan report")
    preview_response = preview(client)
    assert preview_response.status_code == 200
    with test_session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Schedule)) == 0

    payload = confirmation_payload(preview_response.json())
    first = client.post("/api/planning/confirm", json=payload, headers=csrf_headers(client))
    second = client.post("/api/planning/confirm", json=payload, headers=csrf_headers(client))
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    with test_session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Schedule)) == 1
        assert db.scalar(select(func.count()).select_from(ScheduleItem)) == 1


def test_invalid_confirmation_rolls_back_completely(
    client: TestClient, test_session_factory: sessionmaker[Session]
) -> None:
    register(client)
    put_preferences(client)
    create_task(client, "Outside hours")
    body = preview(client).json()
    payload = confirmation_payload(body)
    payload["slots"][0]["start_at"] = "2026-11-30T08:00:00Z"
    payload["slots"][0]["end_at"] = "2026-11-30T09:00:00Z"
    response = client.post("/api/planning/confirm", json=payload, headers=csrf_headers(client))
    assert response.status_code == 422
    with test_session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Schedule)) == 0
        assert db.scalar(select(func.count()).select_from(ScheduleItem)) == 0


def test_cross_user_task_cannot_be_confirmed(client: TestClient) -> None:
    register(client, "task-owner@example.com")
    create_task(client, "Private task")
    put_preferences(client)
    first_preview = preview(client).json()
    payload = confirmation_payload(first_preview)
    with TestClient(app) as second:
        register(second, "other-planner@example.com")
        put_preferences(second)
        response = second.post("/api/planning/confirm", json=payload, headers=csrf_headers(second))
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_proposal_token"


def test_planning_migration_constraints_and_indexes(
    test_session_factory: sessionmaker[Session],
) -> None:
    inspector = inspect(test_session_factory.kw["bind"])
    assert inspector.get_pk_constraint("planning_preferences")["constrained_columns"] == ["user_id"]
    assert inspector.get_foreign_keys("schedule_items")[0]
    schedule_item_uniques = {tuple(item["column_names"]) for item in inspector.get_unique_constraints("schedule_items")}
    assert {("schedule_id", "task_id"), ("schedule_id", "position")}.issubset(schedule_item_uniques)


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("get", "/api/planning/preferences", None),
        ("put", "/api/planning/preferences", PREFERENCES),
        ("post", "/api/planning/preview", RANGE),
        ("post", "/api/planning/confirm", {}),
    ],
)
def test_planning_endpoints_require_authentication(
    client: TestClient, method: str, path: str, payload: dict | None
) -> None:
    response = client.request(method, path, json=payload)
    assert response.status_code == 401


def test_default_preview_horizon_is_seven_local_days(client: TestClient) -> None:
    register(client)
    response = preview(client, {})
    assert response.status_code == 200
    start = date.fromisoformat(response.json()["start_date"])
    end = date.fromisoformat(response.json()["end_date"])
    assert end - start == timedelta(days=6)


def test_duplicate_tasks_in_confirmation_are_rejected(client: TestClient) -> None:
    register(client)
    put_preferences(client)
    task = create_task(client, "One task")
    slot = {
        "task_id": task["id"],
        "start_at": "2026-11-30T09:00:00Z",
        "end_at": "2026-11-30T10:00:00Z",
        "position": 0,
    }
    response = client.post(
        "/api/planning/confirm",
        json={"proposal_token": str(uuid4()), **RANGE, "slots": [slot, {**slot, "position": 1}]},
        headers=csrf_headers(client),
    )
    assert response.status_code == 422


def test_confirmation_rejects_overlap_and_missing_break(
    client: TestClient, test_session_factory: sessionmaker[Session]
) -> None:
    register(client)
    put_preferences(client)
    create_task(client, "First")
    create_task(client, "Second")
    body = preview(client).json()
    payload = confirmation_payload(body)
    assert len(payload["slots"]) == 2
    payload["slots"][1]["start_at"] = payload["slots"][0]["end_at"]
    payload["slots"][1]["end_at"] = (
        datetime.fromisoformat(payload["slots"][1]["start_at"].replace("Z", "+00:00"))
        + timedelta(minutes=60)
    ).isoformat()
    response = client.post("/api/planning/confirm", json=payload, headers=csrf_headers(client))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_proposal_token"
    with test_session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Schedule)) == 0


def test_confirmation_validator_rejects_overlap_and_missing_break() -> None:
    first = model_task("First")
    second = model_task("Second")
    slots = [
        ConfirmedSlotRequest(
            task_id=first.id,
            start_at=datetime(2026, 11, 30, 9, tzinfo=UTC),
            end_at=datetime(2026, 11, 30, 10, tzinfo=UTC),
            position=0,
        ),
        ConfirmedSlotRequest(
            task_id=second.id,
            start_at=datetime(2026, 11, 30, 10, tzinfo=UTC),
            end_at=datetime(2026, 11, 30, 11, tzinfo=UTC),
            position=1,
        ),
    ]
    with pytest.raises(ScheduleValidationError) as caught:
        validate_confirmed_slots(
            slots,
            {first.id: first, second.id: second},
            engine_settings(),
            date(2026, 11, 30),
            date(2026, 12, 6),
        )
    assert caught.value.code == "slots_overlap_or_break_missing"


def test_confirmation_rejects_invented_token_and_modified_preview_slot(
    client: TestClient, test_session_factory: sessionmaker[Session]
) -> None:
    register(client)
    put_preferences(client)
    create_task(client, "Bound task")
    body = preview(client).json()
    payload = confirmation_payload(body)

    invented = {**payload, "proposal_token": str(uuid4())}
    invented_response = client.post(
        "/api/planning/confirm", json=invented, headers=csrf_headers(client)
    )
    assert invented_response.status_code == 422
    assert invented_response.json()["error"]["code"] == "invalid_proposal_token"

    payload["slots"][0]["start_at"] = "2026-11-30T10:00:00Z"
    payload["slots"][0]["end_at"] = "2026-11-30T11:00:00Z"
    modified_response = client.post(
        "/api/planning/confirm", json=payload, headers=csrf_headers(client)
    )
    assert modified_response.status_code == 422
    assert modified_response.json()["error"]["code"] == "invalid_proposal_token"
    with test_session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Schedule)) == 0


def test_nonexistent_dst_working_time_is_not_scheduled() -> None:
    task = model_task("DST gap task", minutes=30)
    settings = engine_settings(
        available_weekdays=(6,),
        daily_start_time=time(2, 30),
        daily_end_time=time(4),
        daily_capacity_minutes=60,
        timezone="America/New_York",
    )
    proposal = generate_schedule(tasks=[task], settings=settings, start_date=date(2026, 3, 8), end_date=date(2026, 3, 8))
    assert proposal.slots == []
    assert proposal.unscheduled[0].reason_code == "NO_AVAILABLE_DAY"
