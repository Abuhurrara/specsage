"""Choose providers from the settings."""

from functools import lru_cache

from app.core.config import ProviderName, Settings, get_settings
from app.providers.base import Embedder, Generator
from app.providers.fake import FakeProvider
from app.providers.resilience import Pacer, Resilience


def _build(name: ProviderName, settings: Settings) -> FakeProvider | Embedder | Generator:
    resilience = Resilience(
        timeout=settings.ai_timeout_seconds,
        max_attempts=settings.ai_max_attempts,
        pacer=Pacer(settings.ai_requests_per_minute),
    )
    if name == "gemini":
        from app.providers.gemini import GeminiProvider

        return GeminiProvider(settings, resilience)
    if name == "openai":
        from app.providers.openai import OpenAIProvider

        return OpenAIProvider(settings, resilience)
    return FakeProvider()


@lru_cache
def get_generator() -> Generator:
    settings = get_settings()
    return _build(settings.ai_provider, settings)  # type: ignore[return-value]


@lru_cache
def get_embedder() -> Embedder:
    settings = get_settings()
    return _build(settings.active_embedding_provider, settings)  # type: ignore[return-value]


def embedding_model_id(settings: Settings) -> str:
    """The active vector space, available even when no API key is set."""
    name = settings.active_embedding_provider
    if name == "fake":
        return FakeProvider.model_id
    model = settings.gemini_embedding_model if name == "gemini" else settings.openai_embedding_model
    return f"{name}:{model}"


def is_configured(settings: Settings) -> bool:
    keys = {
        "gemini": settings.gemini_api_key,
        "openai": settings.openai_api_key,
        "fake": "not needed",
    }
    return bool(keys[settings.ai_provider] and keys[settings.active_embedding_provider])
