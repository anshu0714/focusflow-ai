"""Groq REST adapter for validated task extraction."""
import logging

import httpx

from app.ai.base import AIProviderFailure, AIProviderInvalidResponse, AIProviderTimeout, AIProviderUnavailable
from app.ai.ollama import SYSTEM_PROMPT
from app.schemas import AIProviderOutput

logger = logging.getLogger(__name__)


class GroqProvider:
    name = "groq"

    def __init__(self, api_key: str, model: str, timeout_seconds: float) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def extract_tasks(self, note: str) -> AIProviderOutput:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"<untrusted_note>\n{note}\n</untrusted_note>"},
            ],
            "temperature": 0,
            "max_completion_tokens": 4096,
            "reasoning_effort": "low",
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "task_extraction", "strict": False, "schema": AIProviderOutput.model_json_schema()},
            },
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"}, json=payload,
                )
                response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise AIProviderTimeout from exc
        except httpx.HTTPStatusError as exc:
            logger.warning("Groq request failed: HTTP %s", exc.response.status_code)
            raise AIProviderUnavailable from exc
        except httpx.ConnectError as exc:
            raise AIProviderUnavailable from exc
        except httpx.HTTPError as exc:
            raise AIProviderFailure from exc
        try:
            choice = response.json()["choices"][0]
            if choice.get("finish_reason") != "stop":
                raise ValueError("Incomplete generation")
            return AIProviderOutput.model_validate_json(choice["message"]["content"])
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIProviderInvalidResponse from exc
