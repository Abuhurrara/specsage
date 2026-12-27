import os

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
)
