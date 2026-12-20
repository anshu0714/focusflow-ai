"""Registration and opaque server-side session endpoints."""

from datetime import timedelta

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.auth_rate_limit import auth_rate_limiter, client_key
from app.dependencies import CsrfProtectedSession, CurrentUser, DatabaseSession
from app.errors import ApiError
from app.models import AuthSession, User, utc_now
from app.schemas import LoginRequest, RegisterRequest, UserResponse
from app.security import (
    DUMMY_PASSWORD_HASH,
    create_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)


router = APIRouter(prefix="/api/auth", tags=["authentication"])


def create_auth_session(db: DatabaseSession, user: User) -> tuple[str, str]:
    raw_session_token = create_token()
    raw_csrf_token = create_token()
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_token(raw_session_token),
            csrf_token_hash=hash_token(raw_csrf_token),
            expires_at=utc_now() + timedelta(seconds=settings.session_lifetime_seconds),
        )
    )
    return raw_session_token, raw_csrf_token


def set_auth_cookies(response: Response, session_token: str, csrf_token: str) -> None:
    common = {
        "max_age": settings.session_lifetime_seconds,
        "secure": settings.secure_cookies,
        "samesite": settings.cookie_samesite,
        "path": "/",
    }
    response.set_cookie(
        key=settings.session_cookie_name,
        value=session_token,
        httponly=True,
        **common,
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        **common,
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(
        settings.session_cookie_name,
        path="/",
        secure=settings.secure_cookies,
        httponly=True,
        samesite=settings.cookie_samesite,
    )
    response.delete_cookie(
        settings.csrf_cookie_name,
        path="/",
        secure=settings.secure_cookies,
        httponly=False,
        samesite=settings.cookie_samesite,
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, response: Response, db: DatabaseSession) -> User:
    if not settings.registration_enabled:
        raise ApiError(403, "registration_disabled", "Contact the project owner for an account.")
    rate_key = client_key(request.client.host if request.client else None, "register")
    if not auth_rate_limiter.allow(rate_key):
        raise ApiError(429, "authentication_rate_limit_exceeded", "Too many authentication attempts. Try again shortly.")
    if db.scalar(select(User.id).where(User.email == str(payload.email))):
        raise ApiError(409, "email_already_registered", "An account with this email already exists.")

    user = User(
        name=payload.name,
        email=str(payload.email),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    try:
        db.flush()
        session_token, csrf_token = create_auth_session(db, user)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "email_already_registered", "An account with this email already exists.") from exc

    db.refresh(user)
    set_auth_cookies(response, session_token, csrf_token)
    return user


@router.post("/login", response_model=UserResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: DatabaseSession) -> User:
    host = request.client.host if request.client else None
    ip_rate_key = client_key(host, "login")
    identity_rate_key = client_key(
        host,
        "login",
        str(payload.email),
    )
    if not auth_rate_limiter.allow(ip_rate_key) or not auth_rate_limiter.allow(identity_rate_key):
        raise ApiError(429, "authentication_rate_limit_exceeded", "Too many authentication attempts. Try again shortly.")
    user = db.scalar(select(User).where(User.email == str(payload.email)))
    password_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    password_valid = verify_password(payload.password, password_hash)
    if user is None or not password_valid:
        raise ApiError(401, "invalid_credentials", "Invalid email or password.")

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
    session_token, csrf_token = create_auth_session(db, user)
    db.commit()
    db.refresh(user)
    auth_rate_limiter.clear(identity_rate_key)
    set_auth_cookies(response, session_token, csrf_token)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response, auth_session: CsrfProtectedSession, db: DatabaseSession) -> None:
    db.delete(auth_session)
    db.commit()
    clear_auth_cookies(response)


@router.get("/me", response_model=UserResponse)
def current_user(user: CurrentUser) -> User:
    return user
