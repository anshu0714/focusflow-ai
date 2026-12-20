import asyncio
from unittest.mock import patch

import httpx
import pytest

from app.ai.base import AIProviderInvalidResponse, AIProviderTimeout, AIProviderTransient, AIProviderUnavailable
from app.ai.gemini import GeminiProvider
from app.ai.groq import GroqProvider
from app.ai.rate_limit import ExtractionRateLimiter
from app.ai.resilience import extract_with_recovery
from app.config import Settings
from app.schemas import AIProviderOutput


def test_neon_url_keeps_ssl_options():
    settings = Settings(_env_file=None, database_url="postgresql://user:pass@host/db?sslmode=require")
    assert settings.database_url == "postgresql+psycopg://user:pass@host/db?sslmode=require"


def test_gemini_requires_key():
    with pytest.raises(ValueError, match="Gemini requires"):
        Settings(_env_file=None, ai_provider="gemini", gemini_api_key=None)


@pytest.mark.parametrize("status,body,error", [
    (200, {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": '{"suggestions":[{"title":"Study","estimated_minutes":30,"priority":"HIGH","priority_explanation":"Due soon"}]}' }]}}]}, None),
    (200, {"candidates": []}, AIProviderInvalidResponse),
    (429, {}, AIProviderUnavailable),
])
def test_gemini_response(status, body, error):
    def handler(request):
        assert request.headers["x-goog-api-key"] == "test-key"
        assert "test-key" not in str(request.url)
        return httpx.Response(status, json=body)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with patch("app.ai.gemini.httpx.AsyncClient", return_value=client):
        provider = GeminiProvider("test-key", "test-model", 10)
        if error:
            with pytest.raises(error):
                asyncio.run(provider.extract_tasks("Study"))
        else:
            assert asyncio.run(provider.extract_tasks("Study")).suggestions[0].title == "Study"



class FakeCloudProvider:
    def __init__(self, name, outcomes):
        self.name = name
        self.outcomes = iter(outcomes)
        self.calls = 0

    async def extract_tasks(self, note):
        self.calls += 1
        result = next(self.outcomes)
        if isinstance(result, Exception):
            raise result
        return result


@pytest.mark.parametrize("error,primary_calls,expected_provider", [
    (AIProviderTransient(), 2, "gemini"),
    (AIProviderTimeout(), 2, "gemini"),
    (AIProviderUnavailable(), 1, "groq"),
    (AIProviderInvalidResponse(), 1, "groq"),
])
def test_recovery_retries_only_temporary_errors(error, primary_calls, expected_provider):
    output = AIProviderOutput(suggestions=[])
    primary = FakeCloudProvider("gemini", [error, output])
    fallback = FakeCloudProvider("groq", [output])
    result, provider = asyncio.run(extract_with_recovery(primary, fallback, ExtractionRateLimiter(5, 60), "Read report"))
    assert result == output
    assert provider == expected_provider
    assert primary.calls == primary_calls
    assert fallback.calls == int(expected_provider == "groq")


def test_retry_failure_falls_back_once_and_preserves_actual_provider():
    output = AIProviderOutput(suggestions=[])
    primary = FakeCloudProvider("gemini", [AIProviderTransient(), AIProviderTransient()])
    fallback = FakeCloudProvider("groq", [output])
    result, provider = asyncio.run(extract_with_recovery(primary, fallback, ExtractionRateLimiter(5, 60), "Read report"))
    assert result == output and provider == "groq"
    assert primary.calls == 2 and fallback.calls == 1


def test_attempt_budget_counts_retries_and_keeps_fallback_available():
    output = AIProviderOutput(suggestions=[])
    primary = FakeCloudProvider("gemini", [AIProviderTransient()])
    fallback = FakeCloudProvider("groq", [output])
    limiter = ExtractionRateLimiter(5, 60, daily_requests=1)
    result, provider = asyncio.run(extract_with_recovery(primary, fallback, limiter, "Read report"))
    assert result == output and provider == "groq"
    assert primary.calls == fallback.calls == 1
    assert not limiter.allow_provider_attempt("groq")


@pytest.mark.parametrize("status,body,error", [
    (200, {"choices": [{"finish_reason": "stop", "message": {"content": '{"suggestions":[]}'}}]}, None),
    (200, {"choices": [{"finish_reason": "stop", "message": {"content": '{"suggestions":[{"title":"Invalid"}]}'}}]}, AIProviderInvalidResponse),
    (429, {}, AIProviderUnavailable),
])
def test_groq_validates_response(status, body, error):
    def handler(request):
        assert request.headers["Authorization"] == "Bearer test-key"
        assert "test-key" not in str(request.url)
        return httpx.Response(status, json=body)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with patch("app.ai.groq.httpx.AsyncClient", return_value=client):
        provider = GroqProvider("test-key", "openai/gpt-oss-20b", 10)
        if error:
            with pytest.raises(error):
                asyncio.run(provider.extract_tasks("Review report"))
        else:
            assert asyncio.run(provider.extract_tasks("Review report")).suggestions == []


def test_both_providers_unavailable_returns_safe_error():
    primary = FakeCloudProvider("gemini", [AIProviderUnavailable()])
    fallback = FakeCloudProvider("groq", [AIProviderUnavailable()])
    with pytest.raises(AIProviderUnavailable):
        asyncio.run(extract_with_recovery(primary, fallback, ExtractionRateLimiter(5, 60), "Review report"))
    assert primary.calls == fallback.calls == 1


def test_primary_success_does_not_call_groq():
    primary = FakeCloudProvider("gemini", [AIProviderOutput(suggestions=[])])
    fallback = FakeCloudProvider("groq", [])
    _, provider = asyncio.run(extract_with_recovery(primary, fallback, ExtractionRateLimiter(5, 60), "Review report"))
    assert provider == "gemini" and fallback.calls == 0


def test_gemini_503_is_retryable():
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(503)))
    with patch("app.ai.gemini.httpx.AsyncClient", return_value=client):
        with pytest.raises(AIProviderTransient):
            asyncio.run(GeminiProvider("test-key", "test-model", 10).extract_tasks("Review report"))
