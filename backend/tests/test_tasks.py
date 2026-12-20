from datetime import UTC, datetime
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.main import app
from app.models import Task, TaskSource


def register(client: TestClient, email: str = "owner@example.com") -> None:
    response = client.post(
        "/api/auth/register",
        json={"name": "Task Owner", "email": email, "password": "correct horse battery staple"},
    )
    assert response.status_code == 201


def csrf_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get(settings.csrf_cookie_name)
    assert token
    return {"X-CSRF-Token": token}


def task_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "title": "Prepare project report",
        "description": "Draft the architecture section.",
        "due_at": "2026-11-27T10:30:00+05:30",
        "estimated_minutes": 90,
        "priority": "HIGH",
        "status": "TODO",
    }
    payload.update(overrides)
    return payload


def create_task(client: TestClient, **overrides: object):
    return client.post("/api/tasks", json=task_payload(**overrides), headers=csrf_headers(client))


def test_task_creation_is_owned_and_manual(client: TestClient) -> None:
    register(client)
    response = create_task(client)

    assert response.status_code == 201
    body = response.json()
    UUID(body["id"])
    assert body["title"] == "Prepare project report"
    assert body["source"] == "MANUAL"
    assert body["due_at"] == "2026-11-27T05:00:00Z"
    assert "user_id" not in body


def test_task_listing_and_retrieval(client: TestClient) -> None:
    register(client)
    task_id = create_task(client).json()["id"]

    listing = client.get("/api/tasks")
    retrieved = client.get(f"/api/tasks/{task_id}")

    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["id"] == task_id
    assert retrieved.status_code == 200
    assert retrieved.json()["id"] == task_id


def test_task_update_changes_editable_fields_and_timestamp(client: TestClient) -> None:
    register(client)
    original = create_task(client).json()

    response = client.patch(
        f"/api/tasks/{original['id']}",
        json={"title": "Submit project report", "status": "IN_PROGRESS"},
        headers=csrf_headers(client),
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Submit project report"
    assert response.json()["status"] == "IN_PROGRESS"
    assert response.json()["updated_at"] >= original["updated_at"]


def test_task_deletion(client: TestClient) -> None:
    register(client)
    task_id = create_task(client).json()["id"]

    response = client.delete(f"/api/tasks/{task_id}", headers=csrf_headers(client))

    assert response.status_code == 204
    assert client.get(f"/api/tasks/{task_id}").status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        task_payload(title="   "),
        task_payload(estimated_minutes=0),
        task_payload(priority="URGENT"),
        task_payload(status="BLOCKED"),
        task_payload(user_id="client-controlled"),
        task_payload(due_at="2026-11-27T10:30:00"),
    ],
)
def test_invalid_task_input_is_rejected(client: TestClient, payload: dict[str, object]) -> None:
    register(client)
    response = client.post("/api/tasks", json=payload, headers=csrf_headers(client))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_filtering_and_bounded_pagination(client: TestClient) -> None:
    register(client)
    create_task(client, title="Low todo", priority="LOW")
    create_task(client, title="High todo", priority="HIGH")
    create_task(client, title="High complete", priority="HIGH", status="COMPLETED")

    filtered = client.get("/api/tasks?priority=HIGH&status=TODO&limit=1&offset=0")

    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["title"] == "High todo"
    assert client.get("/api/tasks?limit=101").status_code == 422
    assert client.get("/api/tasks?offset=-1").status_code == 422


@pytest.mark.parametrize(
    ("method", "path", "json"),
    [
        ("get", "/api/tasks", None),
        ("get", "/api/tasks/unknown", None),
        ("post", "/api/tasks", task_payload()),
        ("patch", "/api/tasks/unknown", {"title": "Changed"}),
        ("delete", "/api/tasks/unknown", None),
    ],
)
def test_task_endpoints_require_authentication(
    client: TestClient, method: str, path: str, json: dict[str, object] | None
) -> None:
    response = client.request(method, path, json=json)
    assert response.status_code == 401


def test_user_cannot_access_update_or_delete_another_users_task(client: TestClient) -> None:
    register(client, "first@example.com")
    first_task_id = create_task(client).json()["id"]

    with TestClient(app) as second_client:
        register(second_client, "second@example.com")
        assert second_client.get(f"/api/tasks/{first_task_id}").status_code == 404
        assert second_client.patch(
            f"/api/tasks/{first_task_id}",
            json={"title": "Stolen"},
            headers=csrf_headers(second_client),
        ).status_code == 404
        assert second_client.delete(
            f"/api/tasks/{first_task_id}", headers=csrf_headers(second_client)
        ).status_code == 404

    assert client.get(f"/api/tasks/{first_task_id}").status_code == 200


def test_task_writes_require_csrf(client: TestClient) -> None:
    register(client)
    assert client.post("/api/tasks", json=task_payload()).status_code == 403


def test_task_migration_constraints_and_indexes(
    test_session_factory: sessionmaker[Session],
) -> None:
    bind = test_session_factory.kw["bind"]
    inspector = inspect(bind)
    index_names = {index["name"] for index in inspector.get_indexes("tasks")}
    assert {
        "ix_tasks_user_due_at",
        "ix_tasks_user_priority",
        "ix_tasks_user_status",
    }.issubset(index_names)
    foreign_key = inspector.get_foreign_keys("tasks")[0]
    assert foreign_key["referred_table"] == "users"
    assert foreign_key["options"]["ondelete"] == "CASCADE"

    with test_session_factory() as db:
        user_id = db.scalar(text("SELECT id FROM users LIMIT 1"))
        if user_id is None:
            user_id = "00000000-0000-0000-0000-000000000001"
            db.execute(
                text(
                    "INSERT INTO users (id, name, email, password_hash, created_at, updated_at) "
                    "VALUES (:id, 'Test', 'constraint@example.com', 'hash', :now, :now)"
                ),
                {"id": user_id, "now": datetime.now(UTC)},
            )
            db.commit()
        db.add(
            Task(
                user_id=user_id,
                title="Invalid duration",
                estimated_minutes=0,
                priority="MEDIUM",
                status="TODO",
                source=TaskSource.MANUAL.value,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()

@pytest.mark.parametrize("field", ["estimated_minutes", "priority", "status"])
def test_patch_rejects_null_nonnullable_fields(client, field):
    register(client)
    task_id = create_task(client).json()["id"]
    response = client.patch(f"/api/tasks/{task_id}", json={field: None}, headers=csrf_headers(client))
    assert response.status_code == 422


@pytest.mark.parametrize("title", ["!!!", "asdfasdf", "aaaaaaa", "\x00report"])
def test_create_rejects_obvious_invalid_title(client, title):
    register(client)
    assert create_task(client, title=title).status_code == 422
