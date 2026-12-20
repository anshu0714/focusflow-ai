"""Small per-process, per-user limiter for the local MVP."""

from collections import defaultdict, deque
from time import monotonic
from threading import Lock

from app.config import settings


class ExtractionRateLimiter:
    def __init__(self, requests: int, window_seconds: int, daily_requests: int | None = None) -> None:
        self.requests = requests
        self.window_seconds = window_seconds
        self.daily_requests = daily_requests
        self._daily: deque[float] = deque()
        self._provider_attempts: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, user_id: str) -> bool:
        with self._lock:
            now = monotonic()
            cutoff = now - self.window_seconds
            for key in list(self._attempts):
                if self._attempts[key][-1] <= cutoff:
                    del self._attempts[key]
            while self._daily and self._daily[0] <= now - 86400:
                self._daily.popleft()
            if self.daily_requests is not None and len(self._daily) >= self.daily_requests:
                return False
            attempts = self._attempts[user_id]
            while attempts and attempts[0] <= cutoff:
                attempts.popleft()
            if len(attempts) >= self.requests:
                return False
            attempts.append(now)
            if self.daily_requests is not None:
                self._daily.append(now)
            return True

    def allow_provider_attempt(self, provider: str) -> bool:
        """Count actual hosted API calls, including retries, per provider."""
        if self.daily_requests is None or provider not in {"gemini", "groq"}:
            return True
        with self._lock:
            now = monotonic()
            attempts = self._provider_attempts[provider]
            while attempts and attempts[0] <= now - 86400:
                attempts.popleft()
            if len(attempts) >= self.daily_requests:
                return False
            attempts.append(now)
            return True


_rate_limiter = ExtractionRateLimiter(
    requests=settings.ai_rate_limit_requests,
    window_seconds=settings.ai_rate_limit_window_seconds,
    daily_requests=settings.ai_global_daily_requests if settings.ai_provider == "gemini" else None,
)


def get_extraction_rate_limiter() -> ExtractionRateLimiter:
    return _rate_limiter
