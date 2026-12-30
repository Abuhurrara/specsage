"""Application settings, read from environment variables."""

import re
from functools import lru_cache
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# The vector column has a fixed size, so every embedding model must produce it.
# pgvector can index up to 2,000 dimensions; both default models support 1,536.
EMBEDDING_DIMENSIONS = 1536

ProviderName = Literal["gemini", "openai", "fake"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_url: str = "postgresql+psycopg://specsage:specsage@localhost:5433/specsage"

    # Browser access. Comma-separated origins, such as https://app.example.com
    frontend_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://localhost:8000",
    ]
    # How many reverse proxies in front of the API add to X-Forwarded-For. With the wrong
    # number, callers could choose their own address and avoid the limits below.
    trusted_proxy_count: int = Field(0, ge=0, le=5)

    # Accounts
    signup_enabled: bool = True
    session_days: int = Field(7, ge=1, le=90)
    invitation_days: int = Field(7, ge=1, le=30)

    # Limits. Daily limits reset at midnight UTC.
    signups_per_hour: int = Field(10, ge=1)  # from each network address
    questions_per_minute: int = Field(10, ge=1)  # for each person or API key
    uploads_per_hour: int = Field(30, ge=1)  # for each person
    daily_questions: int = Field(100, ge=1)  # for each workspace
    daily_uploads: int = Field(50, ge=1)  # for each workspace
    daily_questions_total: int = Field(500, ge=1)  # for the whole installation
    max_documents: int = Field(200, ge=1)  # stored in each workspace

    # AI providers. "fake" is a deterministic offline stand-in for tests.
    ai_provider: ProviderName = "gemini"
    embedding_provider: ProviderName | None = None  # defaults to ai_provider
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    gemini_utility_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-2"
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-6-luna"
    openai_utility_model: str = "gpt-6-luna"
    openai_embedding_model: str = "text-embedding-3-small"

    ai_timeout_seconds: float = Field(45, gt=0)
    ai_max_attempts: int = Field(3, ge=1, le=10)
    ai_max_output_tokens: int = Field(4096, ge=256)
    # Client-side pacing, useful on free tiers. 0 means no pacing.
    ai_requests_per_minute: int = Field(0, ge=0)
    embedding_batch_size: int = Field(16, ge=1, le=100)

    # Uploads
    max_upload_mb: int = Field(20, ge=1, le=100)
    max_pages: int = Field(300, ge=1)
    max_document_chars: int = Field(2_000_000, ge=1000)
    parse_timeout_seconds: float = Field(120, gt=0)

    # Chunking, in characters
    chunk_max_chars: int = Field(1400, ge=200)
    chunk_overlap_chars: int = Field(200, ge=0)

    # Retrieval
    max_question_chars: int = Field(2000, ge=10)
    retrieval_candidates: int = Field(20, ge=1, le=100)
    max_passages: int = Field(6, ge=1, le=20)
    min_similarity: float = Field(0.55, ge=0, le=1)
    reranker: Literal["llm", "none"] = "llm"
    rerank_min_score: int = Field(4, ge=0, le=10)
    history_messages: int = Field(6, ge=0, le=20)

    # Worker
    worker_poll_seconds: float = Field(2, gt=0)
    worker_lease_seconds: int = Field(300, ge=30)

    @field_validator("gemini_api_key", "openai_api_key", "embedding_provider", mode="before")
    @classmethod
    def blank_is_unset(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("database_url")
    @classmethod
    def use_installed_driver(cls, value: str) -> str:
        # Hosting services show addresses without a driver, or with the old short name.
        return re.sub(r"^postgres(ql)?://", "postgresql+psycopg://", value)

    @field_validator("frontend_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            value = [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        return value

    @field_validator("frontend_origins")
    @classmethod
    def check_origins(cls, value: list[str]) -> list[str]:
        for origin in value:
            parts = urlsplit(origin)
            if (
                parts.scheme not in ("http", "https")
                or f"{parts.scheme}://{parts.netloc}" != origin
            ):
                raise ValueError(f"FRONTEND_ORIGINS has an invalid origin: {origin}")
        return value

    @model_validator(mode="after")
    def check_combinations(self) -> Self:
        if self.chunk_overlap_chars >= self.chunk_max_chars:
            raise ValueError("CHUNK_OVERLAP_CHARS must be smaller than CHUNK_MAX_CHARS")
        if self.environment == "production":
            if not self.frontend_origins or any(
                not origin.startswith("https://") for origin in self.frontend_origins
            ):
                raise ValueError("FRONTEND_ORIGINS must be set to https origins in production")
            if "fake" in (self.ai_provider, self.active_embedding_provider):
                raise ValueError("The fake AI provider cannot be used in production")
            if "specsage:specsage@" in self.database_url:
                raise ValueError("Set a private database password in production")
        return self

    @property
    def secure_cookies(self) -> bool:
        return self.environment == "production"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def active_embedding_provider(self) -> ProviderName:
        return self.embedding_provider or self.ai_provider


@lru_cache
def get_settings() -> Settings:
    return Settings()
