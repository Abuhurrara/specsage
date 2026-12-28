"""The one interface the rest of the application uses to talk to an AI provider."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class PassageInput:
    title: str
    text: str


class Embedder(Protocol):
    # Identifies the vector space, for example "gemini:gemini-embedding-2".
    # Vectors with different IDs must never be compared.
    model_id: str

    async def embed_passages(self, passages: list[PassageInput]) -> list[list[float]]: ...

    async def embed_question(self, question: str) -> list[float]: ...


class Generator(Protocol):
    def stream_text(self, *, instructions: str, prompt: str) -> AsyncIterator[str]:
        """Stream an answer from the main model."""
        ...

    async def generate_json(
        self, *, instructions: str, prompt: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        """Get structured output from the smaller utility model."""
        ...


class ProviderError(Exception):
    """An AI call failed. `retryable` says whether the same call may work later."""

    code = "ai_unavailable"
    message = "The AI service is not available right now. Please try again shortly."
    retryable = True

    def __init__(self, detail: str = "", retry_after: float | None = None) -> None:
        super().__init__(detail or self.code)
        self.retry_after = retry_after


class ProviderRateLimited(ProviderError):
    code = "ai_rate_limited"
    message = "The AI service has reached its usage limit. Please try again later."


class ProviderTimeout(ProviderError):
    code = "ai_timeout"
    message = "The AI service took too long to respond. Please try again."


class ProviderNotConfigured(ProviderError):
    code = "ai_not_configured"
    message = "The AI service is not configured. Ask an administrator to check the API key."
    retryable = False


class ProviderRejected(ProviderError):
    """The provider refused the request itself, so repeating it will not help."""

    code = "ai_request_rejected"
    message = "The AI service could not handle this request."
    retryable = False
