"""Application settings, read from environment variables."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The vector column has a fixed size, so every embedding model must produce it.
# pgvector can index up to 2,000 dimensions; both default models support 1,536.
EMBEDDING_DIMENSIONS = 1536

ProviderName = Literal["gemini", "openai", "fake"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_url: str = "postgresql+psycopg://specsage:specsage@localhost:5433/specsage"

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

    @model_validator(mode="after")
    def check_combinations(self) -> Self:
        if self.chunk_overlap_chars >= self.chunk_max_chars:
            raise ValueError("CHUNK_OVERLAP_CHARS must be smaller than CHUNK_MAX_CHARS")
        if self.environment == "production":
            # Sign-in does not exist yet, so a public deployment would be open to anyone.
            raise ValueError("ENVIRONMENT=production is not supported until authentication exists")
        return self

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def active_embedding_provider(self) -> ProviderName:
        return self.embedding_provider or self.ai_provider


@lru_cache
def get_settings() -> Settings:
    return Settings()
