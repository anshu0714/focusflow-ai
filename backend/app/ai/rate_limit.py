"""Small per-process, per-user limiter for the local MVP."""

from collections import defaultdict, deque
from time import monotonic

from app.config import settings


class ExtractionRateLimiter:
    def __init__(self, requests: int, window_seconds: int) -> None:
        self.requests = requests
        self.window_seconds = window_seconds
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, user_id: str) -> bool:
        now = monotonic()
        cutoff = now - self.window_seconds
        attempts = self._attempts[user_id]
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()
        if len(attempts) >= self.requests:
            return False
        attempts.append(now)
        return True


_rate_limiter = ExtractionRateLimiter(
    requests=settings.ai_rate_limit_requests,
    window_seconds=settings.ai_rate_limit_window_seconds,
)


def get_extraction_rate_limiter() -> ExtractionRateLimiter:
    return _rate_limiter
