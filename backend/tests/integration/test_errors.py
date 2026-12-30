import io
import json
import logging

import pytest

from app.api import deps
from app.core.config import Settings, get_settings
from app.core.logging import JsonFormatter
from app.providers import factory

URL = "/api/v1/ask"


@pytest.fixture
def logs(client):
    """Everything the application logs, formatted as in production."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logging.getLogger().addHandler(handler)
    yield stream
    logging.getLogger().removeHandler(handler)


@pytest.mark.parametrize(
    "body",
    [
        b"[]",
        b'"text"',
        b"null",
        b"42",
        b"",
        b"{not json",
        b"\xff\xfe",
        b"{}",
        b'{"question": 5}',
        b'{"question": ["a"]}',
        b'{"question": "   "}',
        b'{"question": "\\u0000\\ud800\\u200b"}',
        json.dumps({"question": "a" * 2001}).encode(),
        b'{"question": "hi", "conversation_id": "nope"}',
    ],
)
async def test_bad_bodies_are_rejected(client, body):
    response = await client.post(URL, content=body, headers={"content-type": "application/json"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


async def test_input_is_not_echoed_back(client):
    response = await client.post(URL, json={"question": ["private text"]})
    assert "private text" not in response.text


async def test_unknown_route_and_method(client):
    missing = await client.get("/nope")
    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "not_found")
    wrong = await client.get(URL)
    assert (wrong.status_code, wrong.json()["error"]["code"]) == (405, "method_not_allowed")


async def test_request_id(client):
    response = await client.get("/nope", headers={"x-request-id": "abcd1234-test"})
    assert response.headers["x-request-id"] == "abcd1234-test"
    assert response.json()["error"]["request_id"] == "abcd1234-test"
    unsafe = await client.get("/nope", headers={"x-request-id": 'x" injected'})
    assert len(unsafe.headers["x-request-id"]) == 32


async def test_unhandled_error_is_json_and_hides_details(client, logs):
    def broken():
        raise RuntimeError("secret detail")

    client.app.dependency_overrides[deps.get_principal] = broken
    response = await client.get("/api/v1/documents")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret" not in response.text
    assert "unhandled_error" in logs.getvalue()
    assert "secret" not in logs.getvalue()


async def test_missing_api_key_is_a_clear_error(client, monkeypatch):
    without_key = get_settings().model_copy(update={"ai_provider": "gemini"})
    monkeypatch.setattr(factory, "get_settings", lambda: without_key)
    factory.get_embedder.cache_clear()
    factory.get_generator.cache_clear()
    response = await client.post(URL, json={"question": "Hello there?"})
    assert (response.status_code, response.json()["error"]["code"]) == (503, "ai_not_configured")


async def test_health(client):
    body = (await client.get("/health")).json()
    assert body == {
        "status": "ok",
        "database": True,
        "ai_provider": "fake",
        "ai_configured": True,
    }


async def test_logs_never_contain_questions_or_documents(client, add_document, logs):
    await add_document("Annual leave is 25 days for zebras.")
    await client.post(URL, json={"question": "How long is annual leave for zebras?"})
    lines = [json.loads(line) for line in logs.getvalue().splitlines()]
    requests = [line for line in lines if line["message"] == "request"]
    assert requests[0]["path"] == URL
    assert all(line["request_id"] for line in requests)
    assert "zebra" not in logs.getvalue()


PRODUCTION = {
    "environment": "production",
    "frontend_origins": "https://app.example.com",
    "database_url": "postgresql+psycopg://app:private@db/specsage",
    "ai_provider": "gemini",
    "embedding_provider": None,
}


def test_production_settings():
    settings = Settings(**PRODUCTION)
    assert settings.secure_cookies
    assert settings.frontend_origins == ["https://app.example.com"]


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_database_address_from_a_hosting_service(scheme):
    settings = Settings(database_url=f"{scheme}://app:private@db/specsage?sslmode=require")
    assert settings.database_url == "postgresql+psycopg://app:private@db/specsage?sslmode=require"


@pytest.mark.parametrize(
    "change",
    [
        {"frontend_origins": "http://app.example.com"},
        {"frontend_origins": ""},
        {"frontend_origins": "*"},
        {"frontend_origins": "https://app.example.com/path"},
        {"ai_provider": "fake"},
        {"database_url": "postgresql+psycopg://specsage:specsage@db/specsage"},
    ],
)
def test_unsafe_production_settings_are_refused(change):
    with pytest.raises(ValueError, match=r"FRONTEND_ORIGINS|fake AI provider|database password"):
        Settings(**{**PRODUCTION, **change})
