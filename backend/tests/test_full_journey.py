from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.factory import get_ai_provider
from app.ai.rate_limit import ExtractionRateLimiter, get_extraction_rate_limiter
from app.config import settings
from app.main import app
from app.models import Schedule, ScheduleItem, Task
from app.schemas import AIProviderOutput


class JourneyProvider:
    name = "journey-mock"

    async def extract_tasks(self, note: str) -> AIProviderOutput:
        assert "report" in note.lower()
        return AIProviderOutput.model_validate(
            {
                "suggestions": [
                    {
                        "title": "Draft report",
                        "description": "Write the first draft.",
                        "estimated_minutes": 60,
                        "priority": "HIGH",
                        "due_at": None,
                        "priority_explanation": "The report is the main deliverable.",
                        "confidence": 0.9,
                    },
                    {
                        "title": "Review references",
                        "description": None,
                        "estimated_minutes": 45,
                        "priority": "MEDIUM",
                        "due_at": None,
                        "priority_explanation": "References support the report.",
                        "confidence": 0.8,
                    },
                    {
                        "title": "Invented rejected suggestion",
                        "description": None,
                        "estimated_minutes": 30,
                        "priority": "LOW",
                        "due_at": None,
                        "priority_explanation": "Optional cleanup.",
                        "confidence": 0.5,
                    },
                ]
            }
        )


def csrf_headers(client) -> dict[str, str]:
    token = client.cookies.get(settings.csrf_cookie_name)
    assert token
    return {"X-CSRF-Token": token}


def test_complete_day1_through_day5_user_journey(
    client,
    test_session_factory: sessionmaker[Session],
) -> None:
    provider = JourneyProvider()
    app.dependency_overrides[get_ai_provider] = lambda: provider
    app.dependency_overrides[get_extraction_rate_limiter] = lambda: ExtractionRateLimiter(20, 60)
    try:
        credentials = {
            "name": "Integration User",
            "email": "integration@example.com",
            "password": "correct horse battery staple",
        }
        assert client.post("/api/auth/register", json=credentials).status_code == 201

        client.cookies.clear()
        assert client.post(
            "/api/auth/login",
            json={"email": credentials["email"], "password": credentials["password"]},
        ).status_code == 200

        manual = client.post(
            "/api/tasks",
            json={"title": "Manual task", "estimated_minutes": 30, "priority": "LOW"},
            headers=csrf_headers(client),
        )
        assert manual.status_code == 201
        edited = client.patch(
            f"/api/tasks/{manual.json()['id']}",
            json={"title": "Edited manual task", "status": "COMPLETED"},
            headers=csrf_headers(client),
        )
        assert edited.status_code == 200

        extraction = client.post(
            "/api/ai/extract-tasks",
            json={"note": "Draft my report, review references, and optionally clean up notes."},
            headers=csrf_headers(client),
        )
        assert extraction.status_code == 200
        suggestions = extraction.json()["suggestions"]
        assert len(suggestions) == 3

        accepted_titles = ["Edited AI report task", suggestions[1]["title"]]
        for suggestion, title in zip(suggestions[:2], accepted_titles):
            saved = client.post(
                "/api/tasks",
                json={
                    "title": title,
                    "description": suggestion["description"],
                    "estimated_minutes": suggestion["estimated_minutes"],
                    "priority": suggestion["priority"],
                    "due_at": suggestion["due_at"],
                },
                headers=csrf_headers(client),
            )
            assert saved.status_code == 201

        listed = client.get("/api/tasks?limit=100")
        assert listed.status_code == 200
        listed_titles = {task["title"] for task in listed.json()["items"]}
        assert set(accepted_titles).issubset(listed_titles)
        assert suggestions[2]["title"] not in listed_titles

        preferences = client.put(
            "/api/planning/preferences",
            json={
                "available_weekdays": [0, 1, 2, 3, 4],
                "daily_start_time": "09:00:00",
                "daily_end_time": "17:00:00",
                "daily_capacity_minutes": 240,
                "timezone": "UTC",
            },
            headers=csrf_headers(client),
        )
        assert preferences.status_code == 200

        preview = client.post(
            "/api/planning/preview",
            json={"start_date": "2026-11-30", "end_date": "2026-12-06"},
            headers=csrf_headers(client),
        )
        assert preview.status_code == 200
        preview_body = preview.json()
        assert len(preview_body["slots"]) == 2
        revised_slots = preview_body["slots"][:1]
        confirmation = client.post(
            "/api/planning/confirm",
            json={
                "proposal_token": preview_body["proposal_token"],
                "start_date": preview_body["start_date"],
                "end_date": preview_body["end_date"],
                "slots": [
                    {
                        "task_id": slot["task_id"],
                        "start_at": slot["start_at"],
                        "end_at": slot["end_at"],
                        "position": position,
                    }
                    for position, slot in enumerate(revised_slots)
                ],
            },
            headers=csrf_headers(client),
        )
        assert confirmation.status_code == 201
        assert len(confirmation.json()["items"]) == 1

        with test_session_factory() as db:
            assert db.scalar(select(func.count()).select_from(Schedule)) == 1
            assert db.scalar(select(func.count()).select_from(ScheduleItem)) == 1
            assert db.scalar(select(func.count()).select_from(Task)) == 3

        assert client.post("/api/auth/logout", headers=csrf_headers(client)).status_code == 204
        assert client.get("/api/tasks").status_code == 401
        assert client.get("/api/planning/preferences").status_code == 401

        assert client.post(
            "/api/auth/login",
            json={"email": credentials["email"], "password": credentials["password"]},
        ).status_code == 200
        restored = client.get("/api/tasks?limit=100")
        assert restored.status_code == 200
        assert restored.json()["total"] == 3
        assert client.get("/api/planning/preferences").json()["daily_capacity_minutes"] == 240
    finally:
        app.dependency_overrides.pop(get_ai_provider, None)
        app.dependency_overrides.pop(get_extraction_rate_limiter, None)
