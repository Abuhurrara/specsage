import os

from app.core.config import Settings

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://specsage:specsage@localhost:5433/specsage_test"
)
# Set before the application reads its settings. Real keys are blanked so no test can spend quota.
os.environ.update(
    ENVIRONMENT="test",
    DATABASE_URL=TEST_DATABASE_URL,
    AI_PROVIDER="fake",
    EMBEDDING_PROVIDER="",
    GEMINI_API_KEY="",
    OPENAI_API_KEY="",
    RERANKER="llm",
    MAX_UPLOAD_MB="1",
    MIN_SIMILARITY="0.2",
    # High enough to stay out of the way. Tests about limits set their own.
    QUESTIONS_PER_MINUTE="1000",
    UPLOADS_PER_HOUR="1000",
    DAILY_QUESTIONS="1000",
    DAILY_UPLOADS="1000",
    DAILY_QUESTIONS_TOTAL="1000",
)
# A developer's own .env must not change the results.
Settings.model_config["env_file"] = None
