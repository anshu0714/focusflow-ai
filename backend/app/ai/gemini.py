"""Gemini REST adapter; validate every response against the existing task contract."""
import logging

import httpx

from app.ai.base import AIProviderFailure, AIProviderInvalidResponse, AIProviderTimeout, AIProviderTransient, AIProviderUnavailable
from app.ai.ollama import SYSTEM_PROMPT
from app.schemas import AIProviderOutput


logger = logging.getLogger(__name__)


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout_seconds: float) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def extract_tasks(self, note: str) -> AIProviderOutput:
        payload = {
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"parts": [{"text": f"<untrusted_note>\n{note}\n</untrusted_note>"}]}],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": 4096,
                "responseMimeType": "application/json",
                "responseJsonSchema": AIProviderOutput.model_json_schema(),
            },
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
                    headers={"x-goog-api-key": self.api_key}, json=payload,
                )
                response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise AIProviderTimeout from exc
        except httpx.HTTPStatusError as exc:
            logger.warning("Gemini request failed: HTTP %s", exc.response.status_code)
            if exc.response.status_code == 408 or 500 <= exc.response.status_code < 600:
                raise AIProviderTransient from exc
            raise AIProviderUnavailable from exc
        except httpx.ConnectError as exc:
            logger.warning("Gemini connection failed")
            raise AIProviderTransient from exc
        except httpx.HTTPError as exc:
            raise AIProviderFailure from exc
        try:
            candidate = response.json()["candidates"][0]
            if candidate.get("finishReason") != "STOP":
                raise ValueError("Incomplete generation")
            content = "".join(part["text"] for part in candidate["content"]["parts"] if not part.get("thought"))
            return AIProviderOutput.model_validate_json(content)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIProviderInvalidResponse from exc
