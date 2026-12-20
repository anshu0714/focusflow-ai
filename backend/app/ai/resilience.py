"""Bounded recovery for hosted task extraction, without shared request state."""
import asyncio
import logging

from app.ai.base import (
    AIProvider, AIProviderError, AIProviderTimeout, AIProviderTransient, AIProviderUnavailable,
)
from app.ai.rate_limit import ExtractionRateLimiter
from app.schemas import AIProviderOutput

logger = logging.getLogger(__name__)


async def extract_with_recovery(
    provider: AIProvider, fallback: AIProvider | None, limiter: ExtractionRateLimiter, note: str,
) -> tuple[AIProviderOutput, str]:
    async def attempt(candidate: AIProvider) -> tuple[AIProviderOutput, str]:
        if not limiter.allow_provider_attempt(candidate.name):
            raise AIProviderUnavailable
        try:
            # Keep the entire cloud recovery chain under the hosting request timeout.
            if candidate.name in {"gemini", "groq"}:
                async with asyncio.timeout(15):
                    return await candidate.extract_tasks(note), candidate.name
            return await candidate.extract_tasks(note), candidate.name
        except TimeoutError as exc:
            raise AIProviderTimeout from exc

    try:
        try:
            return await attempt(provider)
        except (AIProviderTransient, AIProviderTimeout):
            if provider.name != "gemini":
                raise
            logger.info("Retrying temporary Gemini failure")
            await asyncio.sleep(0.75)
            return await attempt(provider)
    except AIProviderError:
        if provider.name != "gemini" or fallback is None:
            raise
        logger.info("Using Groq fallback after Gemini failure")
        return await attempt(fallback)
