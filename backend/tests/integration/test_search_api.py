import pytest

from app.api import deps
from app.providers.base import ProviderRateLimited
from app.providers.fake import FakeProvider
from tests.integration.conftest import code

URL = "/api/v1/search"
QUERY = {"query": "annual leave"}


async def test_search_returns_the_text_and_its_source(client, add_document):
    leave = await add_document("Annual leave is 25 days.", "leave.txt")
    await add_document("The office opens at nine.", "hours.txt")
    response = await client.post(URL, json=QUERY)
    [result] = response.json()["results"]
    assert result["content"] == "Annual leave is 25 days."
    assert (result["document_name"], result["document_id"]) == ("leave.txt", str(leave.id))
    link = f"/api/v1/documents/{leave.id}/passages/{result['id']}"
    assert (await client.get(link)).json() == result


async def test_arabic_search(client, add_document):
    await add_document("مدة الإجازة السنوية هي 25 يومًا.", "سياسة.txt")
    [result] = (await client.post(URL, json={"query": "الإجازات السنوية"})).json()["results"]
    assert result["document_name"] == "سياسة.txt"


async def test_nothing_related_gives_no_results(client, add_document):
    await add_document("Annual leave is 25 days.")
    response = await client.post(URL, json={"query": "football world cup"})
    assert (response.status_code, response.json()) == (200, {"results": []})


async def test_limit(client, add_document):
    for number in range(3):
        await add_document(f"Annual leave rule {number}.", f"{number}.txt")
    results = (await client.post(URL, json={**QUERY, "limit": 2})).json()["results"]
    assert len(results) == 2


@pytest.mark.parametrize(
    "body",
    [{}, {"query": " "}, {"query": "x" * 2001}, {**QUERY, "limit": 0}, {**QUERY, "limit": 11}],
)
async def test_invalid_requests(client, body):
    assert code(await client.post(URL, json=body)) == (422, "invalid_request")


async def test_other_workspaces_are_not_searched(client, add_document, other_workspace):
    await add_document("Annual leave is 25 days.", "mine.txt")
    await add_document("Annual leave is 99 days.", "theirs.txt", workspace_id=other_workspace)
    results = (await client.post(URL, json=QUERY)).json()["results"]
    assert [r["document_name"] for r in results] == ["mine.txt"]


async def test_search_needs_documents(client):
    assert code(await client.post(URL, json=QUERY)) == (409, "no_documents")


async def test_searches_and_questions_share_the_limits(client, add_document, configure):
    await add_document("Annual leave is 25 days.")
    configure(questions_per_minute=1)
    assert (await client.post(URL, json=QUERY)).status_code == 200
    asked = await client.post("/api/v1/ask", json={"question": "annual leave"})
    assert code(asked) == (429, "too_many_requests")

    configure(daily_questions=2)
    assert (await client.post(URL, json=QUERY)).status_code == 200
    assert code(await client.post(URL, json=QUERY)) == (429, "daily_limit_reached")


async def test_ai_errors_are_explained(client, add_document, app):
    await add_document("Annual leave is 25 days.")

    class Busy(FakeProvider):
        async def embed_question(self, question):
            raise ProviderRateLimited(retry_after=12)

    app.dependency_overrides[deps.embedder] = Busy
    response = await client.post(URL, json=QUERY)
    assert code(response) == (503, "ai_rate_limited")
    assert response.headers["retry-after"] == "12"


async def test_search_starts_no_conversation(client, add_document):
    await add_document("Annual leave is 25 days.")
    await client.post(URL, json=QUERY)
    assert (await client.get("/api/v1/conversations")).json() == []
