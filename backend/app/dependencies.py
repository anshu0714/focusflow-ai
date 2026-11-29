"""Reusable authentication dependencies for protected endpoints."""

from hmac import compare_digest
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_db
from app.errors import ApiError
from app.models import AuthSession, User, utc_now
from app.security import hash_token


DatabaseSession = Annotated[Session, Depends(get_db)]


def get_current_auth_session(request: Request, db: DatabaseSession) -> AuthSession:
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise ApiError(401, "authentication_required", "Authentication is required.")

    auth_session = db.scalar(
        select(AuthSession)
        .options(joinedload(AuthSession.user))
        .where(
            AuthSession.token_hash == hash_token(raw_token),
            AuthSession.expires_at > utc_now(),
        )
    )
    if auth_session is None:
        raise ApiError(401, "authentication_required", "Authentication is required.")
    return auth_session


CurrentAuthSession = Annotated[AuthSession, Depends(get_current_auth_session)]


def get_current_user(auth_session: CurrentAuthSession) -> User:
    return auth_session.user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_csrf(request: Request, auth_session: CurrentAuthSession) -> AuthSession:
    header_token = request.headers.get("X-CSRF-Token")
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    if (
        not header_token
        or not cookie_token
        or not compare_digest(header_token, cookie_token)
        or not compare_digest(hash_token(header_token), auth_session.csrf_token_hash)
    ):
        raise ApiError(403, "csrf_validation_failed", "CSRF validation failed.")
    return auth_session


CsrfProtectedSession = Annotated[AuthSession, Depends(require_csrf)]
