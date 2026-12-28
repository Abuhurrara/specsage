from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.api import deps
from app.models import Conversation, Message, Role
from app.providers.base import ProviderRateLimited
from app.providers.fake import FakeProvider

API = "/api/v1"
KNOWN = "How many days of annual leave?"
UNKNOWN = "Who won the football world cup?"


@pytest.fixture
def ask(add_document):
    async def ask(client, question):
        response = await client.post(f"{API}/ask", json={"question": question})
        return response.json()

    return ask


@pytest.fixture
async def policy(add_document):
    return await add_document("Annual leave is 25 days.")


async def usage(client, **params):
    response = await client.get(f"{API}/usage", params=params)
    assert response.status_code == 200, response.text
    return response.json()


async def test_empty_workspace(client):
    result = await usage(client, days=7)
    assert len(result["days"]) == 7
    assert result["days"][-1]["day"] == datetime.now(UTC).date().isoformat()
    assert result["questions"] == result["documents"] == 0
    assert result["median_response_ms"] is None
    assert result["unanswered"] == []


async def test_numbers_match_the_stored_chats(client, app, ask, policy, sessions):
    good = await ask(client, KNOWN)
    missing = await ask(client, UNKNOWN)
    assert (good["status"], missing["status"]) == ("answered", "not_found")

    class Broken(FakeProvider):
        async def stream_text(self, *, instructions, prompt):
            raise ProviderRateLimited
            yield ""

    app.dependency_overrides[deps.generator] = Broken
    await ask(client, KNOWN)

    async with sessions() as session, session.begin():
        for answer, duration in ((good, 1000), (missing, 3000)):
            await session.execute(
                update(Message)
                .where(Message.id == answer["message_id"])
                .values(duration_ms=duration)
            )
    url = f"{API}/messages/{good['message_id']}/feedback"
    assert (await client.put(url, json={"feedback": "helpful"})).status_code == 204

    result = await usage(client)
    names = ("questions", "answered", "not_found", "failed", "helpful", "unhelpful")
    assert [result[name] for name in names] == [3, 1, 1, 1, 1, 0]
    assert result["median_response_ms"] == 2000
    assert (result["documents"], result["documents_ready"]) == (1, 1)
    assert [item["question"] for item in result["unanswered"]] == [UNKNOWN]
    today = result["days"][-1]
    assert (today["answered"], today["not_found"], today["failed"]) == (1, 1, 1)


async def test_only_the_chosen_days_count(client, ask, policy, sessions):
    await ask(client, KNOWN)
    async with sessions() as session, session.begin():
        await session.execute(
            update(Message).values(created_at=datetime.now(UTC) - timedelta(days=8))
        )
    assert (await usage(client, days=7))["questions"] == 0
    longer = await usage(client, days=30)
    assert longer["questions"] == 1
    assert longer["days"][-9]["answered"] == 1


@pytest.mark.parametrize("days", [0, 91, "x"])
async def test_invalid_days(client, days):
    assert (await client.get(f"{API}/usage", params={"days": days})).status_code == 422


async def test_members_see_totals_but_not_questions(client, sign_in, workspace_id, ask, policy):
    await ask(client, UNKNOWN)
    member = await sign_in(workspace_id, "member@example.com", Role.MEMBER)
    result = await usage(member)
    assert result["not_found"] == 1
    assert result["unanswered"] is None


async def test_numbers_stay_inside_the_workspace(client, sign_in, other_workspace, ask, policy):
    await ask(client, UNKNOWN)
    outsider = await sign_in(other_workspace, "outsider@example.com")
    result = await usage(outsider)
    assert (result["questions"], result["documents"], result["unanswered"]) == (0, 0, [])


async def test_feedback_can_be_changed_and_removed(client, ask, policy):
    answer = await ask(client, KNOWN)
    url = f"{API}/messages/{answer['message_id']}/feedback"
    for value in ("helpful", "unhelpful", None):
        assert (await client.put(url, json={"feedback": value})).status_code == 204
        chat = (await client.get(f"{API}/conversations/{answer['conversation_id']}")).json()
        assert chat["messages"][1]["feedback"] == value
    assert (await client.put(url, json={"feedback": "great"})).status_code == 422


async def test_only_your_own_answers_can_be_rated(
    client, sign_in, workspace_id, ask, policy, sessions
):
    answer = await ask(client, KNOWN)
    colleague = await sign_in(workspace_id, "colleague@example.com", Role.OWNER)
    url = f"{API}/messages/{answer['message_id']}/feedback"
    assert (await colleague.put(url, json={"feedback": "unhelpful"})).status_code == 404
    async with sessions() as session:
        question = await session.scalar(
            select(Message.id)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(Message.role == "user")
        )
    url = f"{API}/messages/{question}/feedback"
    assert (await client.put(url, json={"feedback": "helpful"})).status_code == 404


async def test_documents_say_whether_the_caller_may_delete_them(
    client, sign_in, workspace_id, add_document
):
    member = await sign_in(workspace_id, "member@example.com", Role.MEMBER)
    await add_document("One.", "own.txt", uploaded_by=member.user_id)
    await add_document("Two.", "other.txt", uploaded_by=client.user_id)

    async def deletable(caller):
        items = (await caller.get(f"{API}/documents")).json()["items"]
        return {item["name"] for item in items if item["can_delete"]}

    assert await deletable(client) == {"own.txt", "other.txt"}
    assert await deletable(member) == {"own.txt"}
