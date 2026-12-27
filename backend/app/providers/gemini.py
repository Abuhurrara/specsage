"""Google Gemini."""

import json
import re
from collections.abc import AsyncIterator
from typing import Any

from google import genai
from google.genai import errors, types

from app.core.config import EMBEDDING_DIMENSIONS, Settings
from app.providers.base import (
    PassageInput,
    ProviderError,
    ProviderNotConfigured,
    ProviderRateLimited,
    ProviderRejected,
    ProviderTimeout,
)
from app.providers.resilience import Resilience

_RETRY_DELAY = re.compile(r"(\d+(?:\.\d+)?)s")


class GeminiProvider:
    def __init__(self, settings: Settings, resilience: Resilience) -> None:
        if settings.gemini_api_key is None:
            raise ProviderNotConfigured("GEMINI_API_KEY is not set")
        self._client = genai.Client(
            api_key=settings.gemini_api_key.get_secret_value(),
            http_options=types.HttpOptions(
                timeout=round(settings.ai_timeout_seconds * 1000),
                # Retries happen in Resilience only, so each attempt is one request.
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        self._settings = settings
        self._resilience = resilience
        self.model_id = f"gemini:{settings.gemini_embedding_model}"

    async def embed_passages(self, passages: list[PassageInput]) -> list[list[float]]:
        # gemini-embedding-2 takes the task as a text prefix instead of a task_type field.
        return await self._embed([f"title: {p.title or 'none'} | text: {p.text}" for p in passages])

    async def embed_question(self, question: str) -> list[float]:
        return (await self._embed([f"task: question answering | query: {question}"]))[0]

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        # One Content object per text: plain strings would be merged into a single vector.
        contents = [types.Content(parts=[types.Part(text=text)]) for text in texts]

        async def request() -> list[list[float]]:
            try:
                response = await self._client.aio.models.embed_content(
                    model=self._settings.gemini_embedding_model,
                    contents=contents,
                    config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMENSIONS),
                )
            except Exception as exc:
                raise _translate(exc) from exc
            vectors = [list(item.values or []) for item in response.embeddings or []]
            if len(vectors) != len(texts):
                raise ProviderError("unexpected number of embeddings")
            return vectors

        return await self._resilience.call("embed", request)

    async def stream_text(self, *, instructions: str, prompt: str) -> AsyncIterator[str]:
        async def request() -> AsyncIterator[str]:
            try:
                events: Any = await self._client.aio.interactions.create(
                    model=self._settings.gemini_model,
                    system_instruction=instructions,
                    input=prompt,
                    generation_config={
                        "thinking_level": "low",
                        "max_output_tokens": self._settings.ai_max_output_tokens,
                    },
                    store=False,  # the API keeps requests by default
                    stream=True,
                )
                completed = False
                async for event in events:
                    if event.event_type == "step.delta" and event.delta.type == "text":
                        yield event.delta.text
                    elif event.event_type == "interaction.completed":
                        completed = event.interaction.status == "completed"
                    elif event.event_type == "error":
                        raise ProviderError("error event in stream")
            except Exception as exc:
                raise _translate(exc) from exc
            if not completed:
                raise ProviderError("the answer was cut off")

        async for piece in self._resilience.stream("generate", request):
            yield piece

    async def generate_json(
        self, *, instructions: str, prompt: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        async def request() -> dict[str, Any]:
            try:
                interaction: Any = await self._client.aio.interactions.create(
                    model=self._settings.gemini_utility_model,
                    system_instruction=instructions,
                    input=prompt,
                    generation_config={"thinking_level": "minimal", "max_output_tokens": 2048},
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": schema,
                    },
                    store=False,
                )
            except Exception as exc:
                raise _translate(exc) from exc
            return parse_json_object(interaction.output_text)

        return await self._resilience.call("generate_json", request)


def parse_json_object(text: str | None) -> dict[str, Any]:
    try:
        value = json.loads(text or "")
    except json.JSONDecodeError as exc:
        raise ProviderError("invalid JSON in structured output") from exc
    if not isinstance(value, dict):
        raise ProviderError("structured output is not an object")
    return value


def _translate(exc: Exception) -> Exception:
    """Map SDK errors to ours. The two Gemini APIs raise different exception classes."""
    if isinstance(exc, ProviderError):
        return exc
    status = getattr(exc, "status_code", None)
    if status is None and isinstance(exc, errors.APIError):
        status = exc.code
    if isinstance(status, int):
        return error_for_status(status, _retry_after(exc), str(exc))
    # Matched by name, because the SDK does not promise which HTTP library it uses.
    if any("Timeout" in cls.__name__ for cls in type(exc).__mro__):
        return ProviderTimeout()
    return ProviderError(type(exc).__name__)


def error_for_status(status: int, retry_after: float | None, detail: str = "") -> ProviderError:
    if status == 429:
        return ProviderRateLimited(retry_after=retry_after)
    if status in (401, 403) or (status == 400 and "API key" in detail):
        return ProviderNotConfigured(f"HTTP {status}")
    if status in (408, 504):
        return ProviderTimeout(f"HTTP {status}")
    if 400 <= status < 500 and status != 409:
        return ProviderRejected(f"HTTP {status}")
    return ProviderError(f"HTTP {status}", retry_after=retry_after)


def _retry_after(exc: Exception) -> float | None:
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    value = headers.get("retry-after", "")
    if value.replace(".", "", 1).isdigit():
        return float(value)
    # Quota errors carry the wait in a RetryInfo detail instead of a header.
    match = re.search(r"retryDelay\W+" + _RETRY_DELAY.pattern, str(exc))
    return float(match.group(1)) if match else None
