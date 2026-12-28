"""OpenAI, an optional alternative to Gemini."""

from collections.abc import AsyncIterator
from typing import Any

import openai

from app.core.config import EMBEDDING_DIMENSIONS, Settings
from app.providers.base import (
    PassageInput,
    ProviderError,
    ProviderNotConfigured,
    ProviderTimeout,
)
from app.providers.gemini import error_for_status, parse_json_object
from app.providers.resilience import Resilience


class OpenAIProvider:
    def __init__(self, settings: Settings, resilience: Resilience) -> None:
        if settings.openai_api_key is None:
            raise ProviderNotConfigured("OPENAI_API_KEY is not set")
        self._client = openai.AsyncOpenAI(
            api_key=settings.openai_api_key.get_secret_value(),
            timeout=settings.ai_timeout_seconds,
            max_retries=0,  # retries happen in Resilience only
        )
        self._settings = settings
        self._resilience = resilience
        self.model_id = f"openai:{settings.openai_embedding_model}"

    async def embed_passages(self, passages: list[PassageInput]) -> list[list[float]]:
        return await self._embed([f"{p.title}\n{p.text}" for p in passages])

    async def embed_question(self, question: str) -> list[float]:
        return (await self._embed([question]))[0]

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        async def request() -> list[list[float]]:
            try:
                response = await self._client.embeddings.create(
                    model=self._settings.openai_embedding_model,
                    input=texts,
                    dimensions=EMBEDDING_DIMENSIONS,
                )
            except Exception as exc:
                raise _translate(exc) from exc
            if len(response.data) != len(texts):
                raise ProviderError("unexpected number of embeddings")
            return [item.embedding for item in sorted(response.data, key=lambda d: d.index)]

        return await self._resilience.call("embed", request)

    async def stream_text(self, *, instructions: str, prompt: str) -> AsyncIterator[str]:
        async def request() -> AsyncIterator[str]:
            completed = False
            try:
                events = await self._client.responses.create(
                    model=self._settings.openai_model,
                    instructions=instructions,
                    input=prompt,
                    reasoning={"effort": "low"},
                    max_output_tokens=self._settings.ai_max_output_tokens,
                    store=False,
                    stream=True,
                )
                async for event in events:
                    if event.type == "response.output_text.delta":
                        yield event.delta
                    elif event.type == "response.completed":
                        completed = True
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
                response = await self._client.responses.create(
                    model=self._settings.openai_utility_model,
                    instructions=instructions,
                    input=prompt,
                    reasoning={"effort": "none"},
                    max_output_tokens=2048,
                    text={
                        "format": {
                            "type": "json_schema",
                            "name": "result",
                            "schema": schema,
                            "strict": True,
                        }
                    },
                    store=False,
                )
            except Exception as exc:
                raise _translate(exc) from exc
            return parse_json_object(response.output_text)

        return await self._resilience.call("generate_json", request)


def _translate(exc: Exception) -> Exception:
    if isinstance(exc, ProviderError):
        return exc
    if isinstance(exc, openai.APITimeoutError):
        return ProviderTimeout()
    if isinstance(exc, openai.APIStatusError):
        value = exc.response.headers.get("retry-after", "")
        retry_after = float(value) if value.replace(".", "", 1).isdigit() else None
        return error_for_status(exc.status_code, retry_after)
    return ProviderError(type(exc).__name__)
