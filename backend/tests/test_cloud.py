import asyncio
from unittest.mock import patch

import httpx
import pytest

from app.ai.base import AIProviderInvalidResponse, AIProviderUnavailable
from app.ai.gemini import GeminiProvider
from app.config import Settings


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
