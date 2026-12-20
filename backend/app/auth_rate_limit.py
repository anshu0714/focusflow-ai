"""Small in-memory authentication abuse limiter for the single-process MVP."""

from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from app.config import settings


class AuthRateLimiter:
    def __init__(self, attempts: int, window_seconds: int) -> None:
        self.attempts = attempts
        self.window_seconds = window_seconds
        self._attempts: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        with self._lock:
            now = monotonic()
            cutoff = now - self.window_seconds
            for expired in list(self._attempts):
                if self._attempts[expired][-1] <= cutoff:
                    del self._attempts[expired]
            attempts = self._attempts[key]
            while attempts and attempts[0] <= cutoff:
                attempts.popleft()
            if len(attempts) >= self.attempts:
                return False
            attempts.append(now)
            return True

    def clear(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._attempts.clear()
            else:
                self._attempts.pop(key, None)


auth_rate_limiter = AuthRateLimiter(
    attempts=settings.auth_rate_limit_attempts,
    window_seconds=settings.auth_rate_limit_window_seconds,
)


def client_key(host: str | None, action: str, identity: str = "") -> str:
    return f"{action}:{host or 'unknown'}:{identity}"
