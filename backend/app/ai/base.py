"""AI provider contract and safe domain-level failures."""

from typing import Protocol

from app.schemas import AIProviderOutput


class AIProvider(Protocol):
    name: str

    async def extract_tasks(self, note: str) -> AIProviderOutput: ...


class AIProviderError(Exception):
    """Base error whose details must not be exposed to API clients."""


class AIProviderUnavailable(AIProviderError):
    pass


class AIProviderTimeout(AIProviderError):
    pass


class AIProviderInvalidResponse(AIProviderError):
    pass


class AIProviderFailure(AIProviderError):
    pass
