"""Authenticated AI task extraction without persistence."""

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends

from app.ai.base import (
    AIProvider,
    AIProviderFailure,
    AIProviderInvalidResponse,
    AIProviderTimeout,
    AIProviderUnavailable,
)
from app.ai.factory import get_ai_provider, get_fallback_provider
from app.ai.resilience import extract_with_recovery
from app.ai.rate_limit import ExtractionRateLimiter, get_extraction_rate_limiter
from app.dependencies import CsrfProtectedSession
from app.errors import ApiError
from app.schemas import AIExtractionRequest, AIExtractionResponse, AITaskSuggestion


router = APIRouter(prefix="/api/ai", tags=["ai"])
ProviderDependency = Annotated[AIProvider, Depends(get_ai_provider)]
LimiterDependency = Annotated[ExtractionRateLimiter, Depends(get_extraction_rate_limiter)]
FallbackDependency = Annotated[AIProvider | None, Depends(get_fallback_provider)]


@router.post("/extract-tasks", response_model=AIExtractionResponse)
async def extract_tasks(
    payload: AIExtractionRequest,
    auth_session: CsrfProtectedSession,
    provider: ProviderDependency,
    limiter: LimiterDependency,
    fallback: FallbackDependency,
) -> AIExtractionResponse:
    if not limiter.allow(auth_session.user_id):
        raise ApiError(429, "ai_rate_limit_exceeded", "Too many extraction requests. Try again shortly.")

    try:
        output, provider_name = await extract_with_recovery(provider, fallback, limiter, payload.note)
    except AIProviderInvalidResponse as exc:
        raise ApiError(502, "ai_invalid_response", "AI extraction returned an invalid response. Try again or add tasks manually.") from exc
    except (AIProviderUnavailable, AIProviderTimeout, AIProviderFailure) as exc:
        raise ApiError(503, "ai_unavailable", "AI extraction is unavailable. You can still add tasks manually.") from exc

    suggestions = [
        AITaskSuggestion(id=str(uuid4()), **suggestion.model_dump())
        for suggestion in output.suggestions
    ]
    return AIExtractionResponse(suggestions=suggestions, provider=provider_name)
