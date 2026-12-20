from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.base import AIProviderInvalidResponse, AIProviderTimeout, AIProviderUnavailable
from app.ai.factory import get_ai_provider, get_fallback_provider
from app.ai.rate_limit import ExtractionRateLimiter, get_extraction_rate_limiter
from app.config import settings
from app.main import app
from app.models import Task
from app.schemas import AIProviderOutput


VALID_OUTPUT = {
    "suggestions": [
        {
            "title": "Submit the project report",
            "description": "Finish and upload the report.",
            "estimated_minutes": 90,
            "priority": "HIGH",
            "due_at": "2026-12-01T17:00:00+05:30",
            "priority_explanation": "The note gives a near, explicit deadline.",
            "confidence": 0.9,
        }
    ]
}


class MockProvider:
    name = "mock"

    def __init__(self, output: dict | None = None, error: Exception | None = None) -> None:
        self.output = output or VALID_OUTPUT
        self.error = error
        self.notes: list[str] = []

    async def extract_tasks(self, note: str) -> AIProviderOutput:
        self.notes.append(note)
        if self.error:
            raise self.error
        return AIProviderOutput.model_validate(self.output)


def register(client: TestClient) -> None:
    response = client.post(
        "/api/auth/register",
        json={
            "name": "AI Reviewer",
            "email": "reviewer@example.com",
            "password": "correct horse battery staple",
        },
    )
    assert response.status_code == 201


def csrf_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get(settings.csrf_cookie_name)
    assert token
    return {"X-CSRF-Token": token}


@pytest.fixture
def mock_provider() -> Generator[MockProvider, None, None]:
    provider = MockProvider()
    app.dependency_overrides[get_ai_provider] = lambda: provider
    app.dependency_overrides[get_extraction_rate_limiter] = lambda: ExtractionRateLimiter(20, 60)
    yield provider
    app.dependency_overrides.pop(get_ai_provider, None)
    app.dependency_overrides.pop(get_extraction_rate_limiter, None)


def extract(client: TestClient, note: str = "Submit the report by 1 December at 5 PM +05:30."):
    return client.post(
        "/api/ai/extract-tasks",
        json={"note": note},
        headers=csrf_headers(client),
    )


def test_successful_extraction(client: TestClient, mock_provider: MockProvider) -> None:
    register(client)
    response = extract(client)

    assert response.status_code == 200
    assert response.json()["provider"] == "mock"
    suggestion = response.json()["suggestions"][0]
    assert suggestion["title"] == "Submit the project report"
    assert suggestion["priority"] == "HIGH"
    assert suggestion["due_at"] == "2026-12-01T11:30:00Z"
    assert suggestion["id"]
    assert mock_provider.notes == ["Submit the report by 1 December at 5 PM +05:30."]


def test_multiple_task_extraction(client: TestClient, mock_provider: MockProvider) -> None:
    mock_provider.output = {
        "suggestions": [
            VALID_OUTPUT["suggestions"][0],
            {
                "title": "Email the supervisor",
                "description": None,
                "estimated_minutes": 15,
                "priority": "MEDIUM",
                "due_at": None,
                "priority_explanation": "It supports the report submission.",
                "confidence": None,
            },
        ]
    }
    register(client)

    response = extract(client, "Finish the report and email my supervisor.")

    assert response.status_code == 200
    assert [item["title"] for item in response.json()["suggestions"]] == [
        "Submit the project report",
        "Email the supervisor",
    ]


def test_uncertain_deadline_remains_missing(client: TestClient, mock_provider: MockProvider) -> None:
    mock_provider.output = {
        "suggestions": [
            {
                **VALID_OUTPUT["suggestions"][0],
                "due_at": None,
                "description": "The note says next week, so the deadline needs confirmation.",
            }
        ]
    }
    register(client)

    response = extract(client, "Finish the report sometime next week.")

    assert response.status_code == 200
    assert response.json()["suggestions"][0]["due_at"] is None


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (AIProviderInvalidResponse(), 502, "ai_invalid_response"),
        (AIProviderTimeout(), 503, "ai_unavailable"),
        (AIProviderUnavailable(), 503, "ai_unavailable"),
    ],
)
def test_provider_failures_are_safe(
    client: TestClient,
    mock_provider: MockProvider,
    error: Exception,
    status: int,
    code: str,
) -> None:
    mock_provider.error = error
    register(client)

    response = extract(client)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert "manually" in response.json()["error"]["message"].lower()


def test_unauthenticated_extraction_is_rejected(client: TestClient) -> None:
    response = client.post("/api/ai/extract-tasks", json={"note": "Read the paper."})
    assert response.status_code == 401


@pytest.mark.parametrize("note", ["", "   ", "x" * 5001])
def test_invalid_note_input_is_rejected(
    client: TestClient, mock_provider: MockProvider, note: str
) -> None:
    register(client)
    response = extract(client, note)
    assert response.status_code == 422
    assert mock_provider.notes == []


def test_extraction_does_not_create_tasks(
    client: TestClient,
    mock_provider: MockProvider,
    test_session_factory: sessionmaker[Session],
) -> None:
    register(client)
    assert extract(client).status_code == 200
    with test_session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Task)) == 0


def test_rate_limit_is_scoped_to_authenticated_user(
    client: TestClient, mock_provider: MockProvider
) -> None:
    limiter = ExtractionRateLimiter(requests=1, window_seconds=60)
    app.dependency_overrides[get_extraction_rate_limiter] = lambda: limiter
    register(client)

    assert extract(client).status_code == 200
    response = extract(client)

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "ai_rate_limit_exceeded"
    assert len(mock_provider.notes) == 1

@pytest.mark.parametrize("note", ["asdfasdf", "!!!", "123456", "aaaaaaaa", "hello", "test test test", "x\x00report"])
def test_obvious_junk_never_reaches_provider(client, mock_provider, note):
    register(client)
    assert extract(client, note).status_code == 422
    assert mock_provider.notes == []


def test_global_cloud_limit_applies_across_users():
    limiter = ExtractionRateLimiter(5, 60, daily_requests=2)
    assert limiter.allow("first")
    assert limiter.allow("second")
    assert not limiter.allow("third")


def test_no_actionable_tasks_can_return_empty(client, mock_provider):
    register(client)
    mock_provider.output = {"suggestions": []}
    response = extract(client, "The weather is sunny today.")
    assert response.status_code == 200
    assert response.json()["suggestions"] == []


@pytest.mark.parametrize("note", [
    "hkatioreatu ao;tqw;otnv;wnt;qtio4nti4tyib4yit34ty",
    "fkbjzxqpo vnmqztwr xjfjqvlp",
    "rtyuiop 3tg5yh8uj 9ik0ol",
])
def test_random_letter_and_digit_notes_never_reach_either_provider(client, mock_provider, note):
    mock_provider.name = "gemini"
    fallback = MockProvider()
    fallback.name = "groq"
    app.dependency_overrides[get_fallback_provider] = lambda: fallback
    try:
        register(client)
        assert extract(client, note).status_code == 422
        assert mock_provider.notes == fallback.notes == []
    finally:
        app.dependency_overrides.pop(get_fallback_provider, None)


@pytest.mark.parametrize("note", [
    "Prepare a presentation on machine learning, spend 45 minutes reviewing research papers, and revise Python fundamentals for 30 minutes.",
    "Implement OAuth PKCE and test PostgreSQL migrations",
    "Review C++ lab 3 and fix issue ABC-123",
    "कल परीक्षा की तैयारी करें",
])
def test_real_notes_with_technical_words_and_non_latin_text_are_accepted(client, mock_provider, note):
    register(client)
    assert extract(client, note).status_code == 200
    assert mock_provider.notes == [note]
