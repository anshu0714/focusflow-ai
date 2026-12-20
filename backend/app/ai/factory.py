"""Environment-driven AI provider construction."""

from functools import lru_cache

from app.ai.base import AIProvider, AIProviderUnavailable
from app.ai.gemini import GeminiProvider
from app.ai.groq import GroqProvider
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


@lru_cache
def get_fallback_provider() -> AIProvider | None:
    if settings.ai_provider == "gemini" and settings.groq_api_key:
        key = settings.groq_api_key.get_secret_value().strip()
        if key:
            return GroqProvider(key, settings.groq_model, settings.ai_timeout_seconds)
    return None
