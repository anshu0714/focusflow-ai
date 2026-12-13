from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.models import AuthSession, User, utc_now
from app.security import hash_token


REGISTER_PAYLOAD = {
    "name": "Anshu Student",
    "email": "Anshu@example.com",
    "password": "correct horse battery staple",
}


def register(client: TestClient) -> None:
    response = client.post("/api/auth/register", json=REGISTER_PAYLOAD)
    assert response.status_code == 201


def csrf_headers(client: TestClient) -> dict[str, str]:
    csrf_token = client.cookies.get(settings.csrf_cookie_name)
    assert csrf_token
    return {"X-CSRF-Token": csrf_token}


def test_initial_migration_creates_expected_schema(
    test_session_factory: sessionmaker[Session],
) -> None:
    bind = test_session_factory.kw["bind"]
    inspector = inspect(bind)

    assert {
        "users",
        "auth_sessions",
        "tasks",
        "planning_preferences",
        "schedules",
        "schedule_items",
        "pilot_runs",
        "task_time_entries",
        "alembic_version",
    }.issubset(
        inspector.get_table_names()
    )
    assert inspector.get_foreign_keys("auth_sessions")[0]["options"]["ondelete"] == "CASCADE"
    with test_session_factory() as db:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "20261213_0005"


def test_registration_normalizes_email_and_stores_hashed_secrets(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
) -> None:
    response = client.post("/api/auth/register", json=REGISTER_PAYLOAD)

    assert response.status_code == 201
    assert response.json()["email"] == "anshu@example.com"
    assert response.json()["name"] == "Anshu Student"
    assert "password" not in response.text
    assert "session" not in response.json()

    raw_session_token = client.cookies.get(settings.session_cookie_name)
    raw_csrf_token = client.cookies.get(settings.csrf_cookie_name)
    assert raw_session_token and raw_csrf_token

    with test_session_factory() as db:
        user = db.scalar(select(User))
        auth_session = db.scalar(select(AuthSession))
        assert user is not None and user.password_hash.startswith("$argon2id$")
        assert auth_session is not None
        assert auth_session.token_hash == hash_token(raw_session_token)
        assert auth_session.csrf_token_hash == hash_token(raw_csrf_token)
        assert raw_session_token not in auth_session.token_hash


def test_duplicate_email_is_rejected_case_insensitively(client: TestClient) -> None:
    register(client)

    duplicate = {**REGISTER_PAYLOAD, "email": "  ANSHU@EXAMPLE.COM  "}
    response = client.post("/api/auth/register", json=duplicate)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_already_registered"


def test_invalid_registration_does_not_echo_password(client: TestClient) -> None:
    response = client.post(
        "/api/auth/register",
        json={"name": " ", "email": "not-an-email", "password": "secret"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert "secret" not in response.text


def test_oversized_request_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/auth/register",
        content=b"x" * (settings.max_request_body_bytes + 1),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_successful_login_uses_generic_user_response(client: TestClient) -> None:
    register(client)
    client.cookies.clear()

    response = client.post(
        "/api/auth/login",
        json={"email": "ANSHU@example.com", "password": REGISTER_PAYLOAD["password"]},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "anshu@example.com"
    assert client.cookies.get(settings.session_cookie_name)
    assert client.cookies.get(settings.csrf_cookie_name)


def test_incorrect_password_returns_generic_error(client: TestClient) -> None:
    register(client)
    client.cookies.clear()

    response = client.post(
        "/api/auth/login",
        json={"email": "anshu@example.com", "password": "incorrect password"},
    )

    assert response.status_code == 401
    assert response.json()["error"] == {
        "code": "invalid_credentials",
        "message": "Invalid email or password.",
        "details": {},
    }


def test_current_user_with_valid_session(client: TestClient) -> None:
    register(client)

    response = client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json()["email"] == "anshu@example.com"


def test_current_user_without_session_is_rejected(client: TestClient) -> None:
    response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


def test_logout_requires_csrf_and_preserves_session_on_failure(client: TestClient) -> None:
    register(client)

    response = client.post("/api/auth/logout")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_validation_failed"
    assert client.get("/api/auth/me").status_code == 200


def test_logout_invalidates_server_side_session(client: TestClient) -> None:
    register(client)
    raw_session_token = client.cookies.get(settings.session_cookie_name)
    assert raw_session_token

    response = client.post("/api/auth/logout", headers=csrf_headers(client))

    assert response.status_code == 204
    client.cookies.set(settings.session_cookie_name, raw_session_token)
    assert client.get("/api/auth/me").status_code == 401


def test_expired_session_is_rejected(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
) -> None:
    register(client)
    raw_session_token = client.cookies.get(settings.session_cookie_name)
    assert raw_session_token

    with test_session_factory() as db:
        auth_session = db.scalar(
            select(AuthSession).where(AuthSession.token_hash == hash_token(raw_session_token))
        )
        assert auth_session is not None
        auth_session.expires_at = utc_now() - timedelta(seconds=1)
        db.commit()

    assert client.get("/api/auth/me").status_code == 401


def test_invalid_session_token_is_rejected(client: TestClient) -> None:
    client.cookies.set(settings.session_cookie_name, "invalid-session-token")

    response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


def test_repeated_failed_logins_are_rate_limited(client: TestClient) -> None:
    register(client)
    client.cookies.clear()
    for _ in range(10):
        response = client.post(
            "/api/auth/login",
            json={"email": "anshu@example.com", "password": "wrong-password"},
        )
        assert response.status_code == 401

    limited = client.post(
        "/api/auth/login",
        json={"email": "anshu@example.com", "password": "wrong-password"},
    )
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "authentication_rate_limit_exceeded"
