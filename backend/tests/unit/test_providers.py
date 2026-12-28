"""Run the real Gemini and OpenAI SDKs against a local server that imitates their HTTP APIs."""

import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import openai
import pytest
from google import genai
from google.genai import types

from app.core.config import EMBEDDING_DIMENSIONS, Settings
from app.providers import resilience
from app.providers.base import (
    PassageInput,
    ProviderError,
    ProviderNotConfigured,
    ProviderRateLimited,
    ProviderRejected,
    ProviderTimeout,
)
from app.providers.gemini import GeminiProvider
from app.providers.openai import OpenAIProvider
from app.providers.resilience import Pacer, Resilience


class StubServer:
    def __init__(self):
        self.replies: list[tuple[int, dict, str]] = []
        self.requests: list[tuple[str, dict]] = []
        self.delay = 0.0
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["content-length"]))
                stub.requests.append((self.path, json.loads(body)))
                time.sleep(stub.delay)
                status, headers, text = stub.replies.pop(0)
                payload = text.encode()
                self.send_response(status)
                headers = {"content-type": "application/json", **headers}
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("content-length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        # close() then waits for open requests, which could otherwise crash Python on exit.
        self._server.daemon_threads = False
        self.url = f"http://127.0.0.1:{self._server.server_port}"
        threading.Thread(target=self._server.serve_forever, args=(0.01,), daemon=True).start()

    def reply(self, body, status=200, **headers):
        text = body if isinstance(body, str) else json.dumps(body)
        self.replies.append((status, {k.replace("_", "-"): v for k, v in headers.items()}, text))

    def stream(self, *items):
        text = "".join(
            f"event: {item.get('event_type') or item['type']}\ndata: {json.dumps(item)}\n\n"
            for item in items
        )
        self.reply(text, content_type="text/event-stream")

    def close(self):
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def server():
    stub = StubServer()
    yield stub
    stub.close()


@pytest.fixture
def delays(monkeypatch):
    slept = []

    async def sleep(seconds):
        slept.append(seconds)

    monkeypatch.setattr(resilience.asyncio, "sleep", sleep)
    return slept


@pytest.fixture
def settings():
    return Settings(gemini_api_key="test-key", openai_api_key="test-key", ai_timeout_seconds=5)


def make_resilience(attempts=3, timeout=5.0):
    return Resilience(timeout=timeout, max_attempts=attempts, pacer=Pacer(0))


@pytest.fixture
def gemini(server, settings, delays):
    provider = GeminiProvider(settings, make_resilience())
    provider._client = genai.Client(
        api_key="test-key",
        http_options=types.HttpOptions(
            base_url=server.url, timeout=5000, retry_options=types.HttpRetryOptions(attempts=1)
        ),
    )
    return provider


@pytest.fixture
def openai_provider(server, settings, delays):
    provider = OpenAIProvider(settings, make_resilience())
    provider._client = openai.AsyncOpenAI(
        api_key="test-key", base_url=f"{server.url}/v1", max_retries=0
    )
    return provider


async def collect(provider):
    return [piece async for piece in provider.stream_text(instructions="rules", prompt="question")]


def text_event(text):
    return {"event_type": "step.delta", "index": 0, "delta": {"type": "text", "text": text}}


def finished(status="completed"):
    return {"event_type": "interaction.completed", "interaction": {"id": "i", "status": status}}


async def test_gemini_embeddings(server, gemini):
    server.reply({"embeddings": [{"values": [1.0, 2.0]}, {"values": [3.0, 4.0]}]})
    vectors = await gemini.embed_passages([PassageInput("Doc", "one"), PassageInput("", "two")])
    assert vectors == [[1.0, 2.0], [3.0, 4.0]]
    path, body = server.requests[0]
    assert path.endswith("gemini-embedding-2:batchEmbedContents")
    texts = [r["content"]["parts"][0]["text"] for r in body["requests"]]
    assert texts == ["title: Doc | text: one", "title: none | text: two"]
    assert {r["outputDimensionality"] for r in body["requests"]} == {EMBEDDING_DIMENSIONS}


async def test_gemini_stream(server, gemini):
    server.stream(text_event("Hello "), text_event("there"), finished())
    assert await collect(gemini) == ["Hello ", "there"]
    _, body = server.requests[0]
    assert (body["model"], body["store"]) == ("gemini-3.8-flash", False)
    assert body["system_instruction"] == "rules"


async def test_gemini_cut_off_answer_is_an_error(server, gemini):
    server.stream(text_event("Hello "), finished("incomplete"))
    with pytest.raises(ProviderError):
        await collect(gemini)
    assert len(server.requests) == 1, "text was already shown, so it must not start again"


async def test_gemini_json(server, gemini):
    output = [{"type": "model_output", "content": [{"type": "text", "text": '{"a": 1}'}]}]
    server.reply({"id": "i", "status": "completed", "model": "m", "steps": output})
    result = await gemini.generate_json(instructions="r", prompt="p", schema={"type": "object"})
    assert result == {"a": 1}
    _, body = server.requests[0]
    assert (body["model"], body["store"]) == ("gemini-3.5-flash-lite", False)


async def test_openai_embeddings(server, openai_provider):
    server.reply(
        {
            "object": "list",
            "model": "m",
            "usage": {"prompt_tokens": 1, "total_tokens": 1},
            "data": [
                {"object": "embedding", "index": 1, "embedding": [3.0]},
                {"object": "embedding", "index": 0, "embedding": [1.0]},
            ],
        }
    )
    vectors = await openai_provider.embed_passages([PassageInput("D", "a"), PassageInput("D", "b")])
    assert vectors == [[1.0], [3.0]]
    assert server.requests[0][1]["dimensions"] == EMBEDDING_DIMENSIONS


async def test_openai_stream(server, openai_provider):
    base = {"sequence_number": 1, "item_id": "x", "output_index": 0, "content_index": 0}
    server.stream(
        {"type": "response.output_text.delta", "delta": "Hi", "logprobs": [], **base},
        {"type": "response.completed", "sequence_number": 2, "response": {"id": "r"}},
    )
    assert await collect(openai_provider) == ["Hi"]
    assert server.requests[0][1]["store"] is False


@pytest.mark.parametrize("name", ["gemini", "openai_provider"])
@pytest.mark.parametrize(
    ("status", "error", "calls"),
    [
        (429, ProviderRateLimited, 3),
        (503, ProviderError, 3),
        (400, ProviderRejected, 1),
        (401, ProviderNotConfigured, 1),
    ],
)
async def test_errors_and_retries(request, server, name, status, error, calls):
    provider = request.getfixturevalue(name)
    for _ in range(3):
        server.reply({"error": {"code": status, "message": "no", "status": "X"}}, status)
    with pytest.raises(error):
        await collect(provider)
    assert len(server.requests) == calls


@pytest.mark.parametrize("name", ["gemini", "openai_provider"])
async def test_embedding_errors_are_translated(request, server, name):
    provider = request.getfixturevalue(name)
    for _ in range(3):
        server.reply({"error": {"code": 429, "message": "no", "status": "X"}}, 429)
    with pytest.raises(ProviderRateLimited):
        await provider.embed_question("q")


async def test_recovers_after_a_failure(server, gemini, delays):
    server.reply({"error": {"code": 503, "message": "busy"}}, 503)
    server.stream(text_event("Hello"), finished())
    assert await collect(gemini) == ["Hello"]
    assert len(delays) == 1


async def test_retry_after_header_is_respected(server, gemini, delays):
    server.reply({"error": {"code": 429, "message": "slow down"}}, 429, retry_after="7")
    server.stream(text_event("Hello"), finished())
    await collect(gemini)
    assert delays == [7.0]


async def test_long_retry_after_fails_at_once(server, gemini, delays):
    server.reply({"error": {"code": 429, "message": "daily quota"}}, 429, retry_after="3600")
    with pytest.raises(ProviderRateLimited) as caught:
        await collect(gemini)
    assert caught.value.retry_after == 3600
    assert delays == []


async def test_backoff_grows(delays):
    async def fail():
        raise ProviderError

    with pytest.raises(ProviderError):
        await make_resilience(attempts=4).call("x", fail)
    assert len(delays) == 3
    assert delays[0] < delays[1] < delays[2]


async def test_timeout():
    async def hang():
        await asyncio.Event().wait()

    with pytest.raises(ProviderTimeout):
        await make_resilience(attempts=1, timeout=0.01).call("x", hang)


async def test_sdk_timeouts_are_translated(server, settings):
    """The SDK's own time limit runs out before ours does."""
    provider = GeminiProvider(settings, make_resilience(attempts=1))
    options = types.HttpOptions(
        base_url=server.url, timeout=100, retry_options=types.HttpRetryOptions(attempts=1)
    )
    provider._client = genai.Client(api_key="test-key", http_options=options)
    server.delay = 0.4
    server.reply({"embeddings": [{"values": [1.0]}]})
    server.stream(text_event("late"), finished())
    with pytest.raises(ProviderTimeout):
        await provider.embed_question("q")
    with pytest.raises(ProviderTimeout):
        await collect(provider)


async def test_pacing_spreads_calls(delays, monkeypatch):
    monkeypatch.setattr(resilience.time, "monotonic", lambda: 100.0)
    pacer = Pacer(30)
    for _ in range(3):
        await pacer.wait()
    assert delays == [0.0, 2.0, 4.0]


def test_missing_key():
    with pytest.raises(ProviderNotConfigured):
        GeminiProvider(Settings(gemini_api_key=""), make_resilience())
