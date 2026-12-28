"""The MCP tools, through a real MCP client and the real API."""

import httpx
import pytest
from mcp import Client

from mcp_server.client import SpecSage
from mcp_server.server import create_server


async def create_key(client):
    response = await client.post("/api/v1/workspace/api-keys", json={"name": "Assistant"})
    return response.json()


@pytest.fixture
def connect(app):
    def connect(key, transport=None):
        transport = transport or httpx.ASGITransport(app=app, raise_app_exceptions=False)
        return Client(create_server(SpecSage("http://test/", key, transport)))

    return connect


@pytest.fixture
async def key(client):
    return (await create_key(client))["key"]


async def failure(assistant, name="ask_documents", arguments=None):
    result = await assistant.call_tool(name, arguments or {"question": "annual leave"})
    assert result.is_error
    return result.content[0].text


async def test_only_three_read_only_tools(connect, key):
    async with connect(key) as assistant:
        tools = (await assistant.list_tools()).tools
        assert "not instructions" in assistant.instructions
    assert {t.name for t in tools} == {"search_documents", "ask_documents", "list_documents"}
    assert all(t.annotations.read_only_hint and t.description for t in tools)


async def test_ask(connect, key, add_document):
    await add_document("Annual leave is 25 days.", "leave.txt")
    async with connect(key) as assistant:
        found = await assistant.call_tool(
            "ask_documents", {"question": "How long is annual leave?"}
        )
        missing = await assistant.call_tool("ask_documents", {"question": "Who won the cup?"})
    assert found.structured_content == {
        "found": True,
        "answer": "Annual leave is 25 days. [1]",
        "citations": [{"document": "leave.txt", "page": None, "section": None, "number": 1}],
    }
    assert missing.structured_content["found"] is False
    assert missing.structured_content["citations"] == []


async def test_search_in_arabic(connect, key, add_document):
    await add_document("مدة الإجازة السنوية هي 25 يومًا.", "سياسة.txt")
    async with connect(key) as assistant:
        result = await assistant.call_tool("search_documents", {"query": "الإجازة", "limit": 1})
    [passage] = result.structured_content["passages"]
    assert passage["document"] == "سياسة.txt"
    assert "25" in passage["text"]


async def test_list(connect, key, add_document):
    await add_document("Annual leave is 25 days.", "leave.txt")
    await add_document(b"%PDF-1.4 broken", "broken.pdf")
    async with connect(key) as assistant:
        result = (await assistant.call_tool("list_documents", {})).structured_content
        page = (await assistant.call_tool("list_documents", {"limit": 1})).structured_content
    assert result["total"] == page["total"] == 2
    assert len(page["documents"]) == 1
    documents = {d["name"]: d for d in result["documents"]}
    assert documents["leave.txt"]["status"] == "ready"
    assert documents["broken.pdf"]["status"] == "failed"
    assert documents["broken.pdf"]["problem"]


async def test_a_key_sees_only_its_own_workspace(
    connect, key, add_document, sign_in, other_workspace
):
    await add_document("Project Falcon has a budget of 7431.", "secret.txt")
    await add_document("Annual leave is 25 days.", "theirs.txt", workspace_id=other_workspace)
    outsider = await sign_in(other_workspace, "outsider@example.com")
    async with connect((await create_key(outsider))["key"]) as assistant:
        replies = [
            await assistant.call_tool("list_documents", {}),
            await assistant.call_tool("search_documents", {"query": "Project Falcon budget"}),
            await assistant.call_tool("ask_documents", {"question": "Project Falcon budget?"}),
        ]
    assert not any(r.is_error for r in replies)
    assert "theirs.txt" in replies[0].content[0].text
    for reply in replies:
        assert "secret" not in reply.model_dump_json()
        assert "7431" not in reply.model_dump_json()


async def test_revoked_key_stops_working(connect, client):
    created = await create_key(client)
    async with connect(created["key"]) as assistant:
        await client.delete(f"/api/v1/workspace/api-keys/{created['id']}")
        assert "The API key is not valid." in await failure(assistant, "list_documents", {})


async def test_failures_are_explained(connect, key, add_document, configure):
    async with connect(key) as assistant:
        assert "Upload a document" in await failure(assistant)
        await add_document("Annual leave is 25 days.")
        configure(questions_per_minute=0)
        assert "Try again in" in await failure(assistant)


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (httpx.ConnectError("secret detail"), "could not be reached"),
        (httpx.ReadTimeout("secret detail"), "took too long"),
        (httpx.Response(200, text="<html>secret detail"), "did not answer like SpecSage"),
        (httpx.Response(502, text="secret detail"), "status 502"),
        (httpx.Response(200, json=["secret detail"]), "did not answer like SpecSage"),
    ],
)
async def test_other_failures_hide_the_details(connect, reply, expected, capfd):
    def handler(request):
        if isinstance(reply, Exception):
            raise reply
        return reply

    async with connect("specsage_x", httpx.MockTransport(handler)) as assistant:
        message = await failure(assistant)
    assert expected in message
    captured = capfd.readouterr()
    assert "secret detail" not in message + captured.out + captured.err


@pytest.mark.parametrize(
    ("url", "key"), [("localhost:8000", "specsage_x"), ("http://x", "é"), ("http://x", "a b")]
)
def test_wrong_settings_are_refused(url, key):
    with pytest.raises(ValueError, match="SPECSAGE_"):
        SpecSage(url, key)
