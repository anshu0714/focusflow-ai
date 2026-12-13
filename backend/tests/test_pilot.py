from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.routers import pilot, tasks
from tests.test_task_timers import create_task, register


def test_pilot_freezes_owned_artifacts_in_order(client, monkeypatch):
    now = datetime(2026, 12, 14, 8, tzinfo=UTC)
    monkeypatch.setattr(tasks, "utc_now", lambda: now)
    monkeypatch.setattr(pilot, "utc_now", lambda: now)
    assert client.get("/api/pilot").status_code == 401
    headers = register(client, "pilot@example.com")
    training_task = create_task(client, headers)
    test_task = create_task(client, headers)
    workload = {"start_date": "2026-12-14", "end_date": "2026-12-14", "task_ids": [test_task.split("/")[-1]]}
    assert client.post("/api/pilot/training", json={"participant": "p01"}).status_code == 403
    assert client.post("/api/pilot/training", json={"participant": "p01"}, headers=headers).status_code == 409
    assert client.post("/api/pilot/workload", json=workload, headers=headers).status_code == 409

    entry = {"entry_id": str(uuid4())}
    assert client.post(f"{training_task}/timer/start", json=entry, headers=headers).status_code == 200
    now += timedelta(minutes=2)
    assert client.patch(training_task, json={"status": "COMPLETED"}, headers=headers).status_code == 200
    response = client.post("/api/pilot/training", json={"participant": "p01"}, headers=headers)
    assert response.status_code == 200, response.text
    saved_training = response.json()["training"]
    assert saved_training["rows"][0]["actual_seconds"] == 120
    assert "title" not in saved_training["rows"][0]
    assert client.post("/api/pilot/workload", json={**workload, "task_ids": [str(uuid4())]}, headers=headers).status_code == 404
    assert client.post("/api/pilot/workload", json={**workload, "task_ids": [training_task.split("/")[-1]]},
                       headers=headers).status_code == 409
    response = client.post("/api/pilot/workload", json=workload, headers=headers)
    assert response.status_code == 200, response.text
    saved_plan = response.json()["workload"]
    assert saved_plan["workloads"][0]["tasks"][0]["estimated_minutes"] == 30
    assert client.post("/api/pilot/testing", headers=headers).status_code == 409

    now += timedelta(minutes=1)
    assert client.post(f"{test_task}/timer/start", json={"entry_id": str(uuid4())}, headers=headers).status_code == 200
    now += timedelta(minutes=3)
    assert client.patch(test_task, json={"status": "COMPLETED"}, headers=headers).status_code == 200
    response = client.post("/api/pilot/testing", headers=headers)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["training"] == saved_training
    assert saved["workload"] == saved_plan
    assert [row["actual_seconds"] for row in saved["testing"]["rows"]] == [180]
    assert client.get("/api/pilot").json() == saved
    assert client.post("/api/pilot/testing", headers=headers).json() == saved

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "evaluation"))
    from duration_snapshot import Snapshot
    from evaluate_duration import held_out_rows
    from replay_scheduler import Workloads

    training = Snapshot.model_validate(saved["training"])
    testing = Snapshot.model_validate(saved["testing"])
    replay_workload = Workloads.model_validate(saved["workload"]).workloads[0]
    assert held_out_rows(training, testing)[0].task == replay_workload.tasks[0].task

    with TestClient(app) as other:
        register(other, "other-pilot@example.com")
        assert other.get("/api/pilot").json() == dict.fromkeys(("participant", "training", "workload", "testing"))
