"""Signed, user-bound, short-lived schedule preview tokens."""

import base64
import hashlib
import hmac
import json
import secrets
import time
import zlib
from dataclasses import dataclass
from datetime import UTC, date, datetime
from uuid import uuid4

from app.config import settings
from app.schemas import ConfirmedSlotRequest, ProposedScheduleSlot


_runtime_secret = secrets.token_bytes(32)


class InvalidPreviewToken(Exception):
    pass


@dataclass(frozen=True)
class PreviewClaims:
    confirmation_key: str
    expires_at: int
    allowed_slots: frozenset[str]


def _key() -> bytes:
    return settings.planning_token_secret.encode() if settings.planning_token_secret else _runtime_secret


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _timestamp(value: datetime) -> str:
    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return aware.isoformat(timespec="seconds")


def slot_fingerprint(task_id: str, start_at: datetime, end_at: datetime) -> str:
    canonical = f"{task_id}|{_timestamp(start_at)}|{_timestamp(end_at)}"
    return hashlib.sha256(canonical.encode()).hexdigest()


def create_preview_token(
    user_id: str,
    start_date: date,
    end_date: date,
    slots: list[ProposedScheduleSlot],
) -> str:
    payload = {
        "v": 1,
        "jti": str(uuid4()),
        "uid": user_id,
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "exp": int(time.time()) + settings.planning_token_lifetime_seconds,
        "slots": sorted(slot_fingerprint(slot.task_id, slot.start_at, slot.end_at) for slot in slots),
    }
    encoded = _b64encode(zlib.compress(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()))
    signature = _b64encode(hmac.digest(_key(), encoded.encode(), "sha256"))
    return f"{encoded}.{signature}"


def decode_preview_token(
    token: str,
    user_id: str,
    start_date: date,
    end_date: date,
) -> PreviewClaims:
    try:
        encoded, supplied_signature = token.split(".", 1)
        expected_signature = _b64encode(hmac.digest(_key(), encoded.encode(), "sha256"))
        if not hmac.compare_digest(supplied_signature, expected_signature):
            raise InvalidPreviewToken
        payload = json.loads(zlib.decompress(_b64decode(encoded)))
        if (
            payload.get("v") != 1
            or payload.get("uid") != user_id
            or payload.get("start") != start_date.isoformat()
            or payload.get("end") != end_date.isoformat()
        ):
            raise InvalidPreviewToken
        confirmation_key = str(payload["jti"])
        expires_at = int(payload["exp"])
        allowed_slots = frozenset(str(value) for value in payload["slots"])
        return PreviewClaims(confirmation_key, expires_at, allowed_slots)
    except (ValueError, TypeError, KeyError, json.JSONDecodeError, zlib.error) as exc:
        raise InvalidPreviewToken from exc


def validate_preview_submission(claims: PreviewClaims, slots: list[ConfirmedSlotRequest]) -> None:
    if claims.expires_at < int(time.time()):
        raise InvalidPreviewToken
    submitted = {
        slot_fingerprint(slot.task_id, slot.start_at, slot.end_at)
        for slot in slots
    }
    if not submitted.issubset(claims.allowed_slots):
        raise InvalidPreviewToken
