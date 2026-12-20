"""Environment-driven AI provider construction."""

from functools import lru_cache

from app.ai.base import AIProvider, AIProviderUnavailable
from app.ai.gemini import GeminiProvider
from app.ai.ollama import OllamaProvider
from app.config import settings


class DisabledProvider:
    name = "disabled"

    async def extract_tasks(self, note: str):
        del note
        raise AIProviderUnavailable


@lru_cache
def get_ai_provider() -> AIProvider:
    if settings.ai_provider == "ollama":
        return OllamaProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout_seconds=settings.ai_timeout_seconds,
        )
    if settings.ai_provider == "gemini" and settings.gemini_api_key:
        return GeminiProvider(settings.gemini_api_key.get_secret_value(), settings.gemini_model, settings.ai_timeout_seconds)
    return DisabledProvider()
