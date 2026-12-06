from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.routers import tasks


def register(client, email):
    assert client.post("/api/auth/register", json={
        "name": "Timer User", "email": email, "password": "timer test password",
    }).status_code == 201
    return {"X-CSRF-Token": client.cookies["focusflow_csrf"]}


def create_task(client, headers):
    response = client.post("/api/tasks", json={"title": "Study", "estimated_minutes": 30}, headers=headers)
    assert response.status_code == 201
    return f"/api/tasks/{response.json()['id']}"


def test_timer_accumulates_and_retries_are_safe(client, monkeypatch):
    now = datetime(2026, 12, 6, tzinfo=UTC)
    monkeypatch.setattr(tasks, "utc_now", lambda: now)
    headers = register(client, "timer@example.com")
    task = create_task(client, headers)
    other = create_task(client, headers)
    first = {"entry_id": str(uuid4())}
    second = {"entry_id": str(uuid4())}

    assert client.post(f"{task}/timer/start", json=first, headers=headers).status_code == 200
    assert client.get(task).json()["active_timer_id"] == first["entry_id"]
    assert client.post(f"{other}/timer/start", json=second, headers=headers).status_code == 409
    now += timedelta(seconds=60)
    assert client.post(f"{task}/timer/start", json=first, headers=headers).status_code == 200
    now += timedelta(seconds=30)
    assert client.post(f"{task}/timer/stop", json=first, headers=headers).json()["tracked_seconds"] == 90
    assert client.post(f"{task}/timer/start", json=second, headers=headers).status_code == 200
    assert client.post(f"{task}/timer/stop", json=first, headers=headers).json()["active_timer_id"] == second["entry_id"]
    now += timedelta(seconds=65)
    completed = client.patch(task, json={"status": "COMPLETED"}, headers=headers).json()
    assert completed["active_timer_id"] is None
    assert completed["tracked_seconds"] == 155
    assert client.post(f"{task}/timer/start", json=first, headers=headers).json()["tracked_seconds"] == 155
    assert client.post(f"{task}/timer/start", json={"entry_id": str(uuid4())}, headers=headers).status_code == 409
    assert client.post(f"{other}/timer/start", json={"entry_id": str(uuid4())}, headers=headers).status_code == 200


def test_timer_requires_csrf_valid_input_and_owned_resources(client):
    headers = register(client, "owner@example.com")
    task = create_task(client, headers)
    entry = {"entry_id": str(uuid4())}
    assert client.post(f"{task}/timer/start", json=entry).status_code == 403
    assert client.post(f"{task}/timer/start", json={"entry_id": "invalid"}, headers=headers).status_code == 422
    assert client.post(f"{task}/timer/start", json=entry, headers=headers).status_code == 200
    with TestClient(app) as other:
        assert other.post(f"{task}/timer/stop", json=entry).status_code == 401
        other_headers = register(other, "other-timer@example.com")
        assert other.post(f"{task}/timer/stop", json=entry, headers=other_headers).status_code == 404
        other_task = create_task(other, other_headers)
        assert other.post(f"{other_task}/timer/stop", json=entry, headers=other_headers).status_code == 404
    assert client.get(task).json()["active_timer_id"] == entry["entry_id"]


def test_feedback_preserves_original_and_updates_completion_total(client, monkeypatch):
    now = datetime(2026, 12, 6, tzinfo=UTC)
    monkeypatch.setattr(tasks, "utc_now", lambda: now)
    headers = register(client, "feedback@example.com")
    task = create_task(client, headers)
    timed_id = str(uuid4())
    manual_id = str(uuid4())
    history = f"{task}/time-entries"
    correction = f"{history}/{timed_id}"
    assert client.post(f"{task}/timer/start", json={"entry_id": timed_id}, headers=headers).status_code == 200
    assert client.patch(correction, json={"duration_seconds": 30}, headers=headers).status_code == 409
    now += timedelta(seconds=120)
    assert client.patch(task, json={"status": "COMPLETED"}, headers=headers).json()["completed_at"] == now.isoformat().replace("+00:00", "Z")
    assert client.patch(correction, json={"duration_seconds": -1}, headers=headers).status_code == 422
    assert client.patch(correction, json={"duration_seconds": 60, "note": "  Interrupted  "}, headers=headers).json()["tracked_seconds"] == 60
    manual = {"entry_id": manual_id, "duration_seconds": 180, "note": "Forgot timer"}
    assert client.post(history, json=manual, headers=headers).json()["tracked_seconds"] == 240
    assert client.post(history, json=manual, headers=headers).json()["tracked_seconds"] == 240
    entries = {entry["id"]: entry for entry in client.get(history).json()}
    assert entries[timed_id]["duration_seconds"] == 120
    assert entries[timed_id]["corrected_seconds"] == 60
    assert entries[timed_id]["note"] == "Interrupted"
    assert entries[manual_id]["source"] == "MANUAL"
    assert client.patch(correction, json={"duration_seconds": None}, headers=headers).json()["tracked_seconds"] == 300
    assert client.patch(task, json={"status": "TODO"}, headers=headers).json()["completed_at"] is None
    with TestClient(app) as other:
        other_headers = register(other, "other-feedback@example.com")
        assert other.get(history).status_code == 404
        assert other.post(history, json=manual, headers=other_headers).status_code == 404
        assert other.patch(correction, json={"note": "Other"}, headers=other_headers).status_code == 404
