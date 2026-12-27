import asyncio

import pytest
from sqlalchemy import func, select, update
from starlette.requests import Request

from app.api import deps
from app.core.config import get_settings
from app.core.db import get_engine
from app.models import ApiKey, Message, UsageCounter, UserSession
from app.providers.base import ProviderRateLimited
from app.providers.fake import FakeProvider
from app.worker import clean_up
from tests.integration.conftest import code

API = "/api/v1"
QUESTION = {"question": "How many days of annual leave?"}


@pytest.fixture
async def policy(add_document):
    return await add_document("Annual leave is 25 days.")


@pytest.fixture
async def key(client):
    response = await client.post(f"{API}/workspace/api-keys", json={"name": "n8n"})
    return response.json()


# API keys


async def test_key_is_shown_once_and_stored_as_a_hash(client, key, sessions):
    assert key["key"].startswith("specsage_")
    [listed] = (await client.get(f"{API}/workspace/api-keys")).json()
    assert "key" not in listed
    assert listed["name"] == "n8n"
    assert key["key"].startswith(listed["prefix"])
    assert len(listed["prefix"]) < 15
    async with sessions() as session:
        stored = await session.scalar(select(ApiKey))
    assert key["key"] not in (stored.key_hash, stored.prefix)


async def test_key_works_without_a_cookie_until_revoked(client, key, new_client, policy):
    integration = new_client(headers={"Authorization": f"Bearer {key['key']}"})
    answer = (await integration.post(f"{API}/ask", json=QUESTION)).json()
    assert answer["status"] == "answered"
    [listed] = (await client.get(f"{API}/workspace/api-keys")).json()
    assert listed["last_used_at"] is not None

    assert (await client.delete(f"{API}/workspace/api-keys/{key['id']}")).status_code == 204
    response = await integration.post(f"{API}/ask", json=QUESTION)
    assert code(response) == (401, "invalid_api_key")


async def test_wrong_keys(client, key, new_client):
    values = ["Bearer wrong", "Bearer ", "", f"Basic {key['key']}", key["key"], "Bearer é"]
    for value in values:
        response = await new_client().get(
            f"{API}/documents", headers={"Authorization": value.encode()}
        )
        assert code(response) == (401, "invalid_api_key"), value
        # A bad key is refused even when the browser is signed in.
        response = await client.get(f"{API}/documents", headers={"Authorization": value.encode()})
        assert code(response) == (401, "invalid_api_key"), value


async def test_session_cookie_is_not_an_api_key(client, new_client):
    token = client.cookies["specsage_session"]
    response = await new_client().get(
        f"{API}/documents", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401


# Rate limits


async def test_sign_in_attempts_are_limited(client, new_client):
    body = {"email": "owner@example.com", "password": "wrong"}
    attacker = new_client(address="203.0.113.5")
    results = [await attacker.post(f"{API}/auth/login", json=body) for _ in range(6)]
    assert [r.status_code for r in results] == [401] * 5 + [429]
    assert code(results[-1]) == (429, "too_many_requests")
    assert 0 < int(results[-1].headers["retry-after"]) <= 300

    right = {**body, "password": "correct horse battery"}
    assert (await attacker.post(f"{API}/auth/login", json=right)).status_code == 429
    elsewhere = new_client(address="203.0.113.6")
    assert (await elsewhere.post(f"{API}/auth/login", json=right)).status_code == 204


async def test_guessing_across_accounts_is_limited(new_client):
    attacker = new_client()
    for n in range(30):
        body = {"email": f"user{n}@example.com", "password": "wrong"}
        assert (await attacker.post(f"{API}/auth/login", json=body)).status_code == 401
    assert (await attacker.post(f"{API}/auth/login", json=body)).status_code == 429


async def test_sign_ups_are_limited(new_client, configure):
    configure(signups_per_hour=1)
    results = []
    for n in range(2):
        body = {"email": f"new{n}@example.com", "password": "correct horse battery"}
        results.append(await new_client().post(f"{API}/auth/register", json=body))
    assert [r.status_code for r in results] == [204, 429]


@pytest.mark.parametrize(
    ("proxies", "header", "expected"),
    [
        (0, "1.1.1.1", "9.9.9.9"),  # nobody is trusted, so the header is ignored
        (1, "1.1.1.1, 2.2.2.2", "2.2.2.2"),  # only the proxy's own entry counts
        (2, "6.6.6.6, 1.1.1.1, 2.2.2.2", "1.1.1.1"),
        (1, "", "9.9.9.9"),
        (1, "nonsense", "unknown"),
        (1, "2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
    ],
)
def test_client_address(proxies, header, expected):
    request = Request(
        {
            "type": "http",
            "client": ("9.9.9.9", 1),
            "headers": [(b"x-forwarded-for", header.encode())] if header else [],
        }
    )
    settings = get_settings().model_copy(update={"trusted_proxy_count": proxies})
    assert deps.get_client_address(request, settings) == expected


async def test_questions_are_limited_for_each_person(
    client,
    sign_in,
    workspace_id,
    policy,
    configure,
):
    configure(questions_per_minute=2)
    colleague = await sign_in(workspace_id, "colleague@example.com")
    results = [await client.post(f"{API}/ask", json=QUESTION) for _ in range(3)]
    assert [r.status_code for r in results] == [200, 200, 429]
    assert (await client.post(f"{API}/ask/stream", json=QUESTION)).status_code == 429
    assert (await colleague.post(f"{API}/ask", json=QUESTION)).status_code == 200


# Daily limits


async def test_daily_questions_hold_under_parallel_requests(
    client,
    policy,
    configure,
    sessions,
):
    configure(daily_questions=3)
    results = await asyncio.gather(*(client.post(f"{API}/ask", json=QUESTION) for _ in range(9)))
    assert sorted(r.status_code for r in results) == [200] * 3 + [429] * 6
    refused = next(r for r in results if r.status_code == 429)
    assert code(refused) == (429, "daily_limit_reached")
    assert int(refused.headers["retry-after"]) <= 86400
    async with sessions() as session:
        asked = select(func.count()).select_from(Message).where(Message.role == "user")
        assert await session.scalar(asked) == 3


async def test_daily_limit_is_separate_for_each_workspace(
    client,
    sign_in,
    other_workspace,
    add_document,
    policy,
    configure,
):
    configure(daily_questions=1)
    await add_document("Annual leave is 30 days.", "b.txt", other_workspace)
    other = await sign_in(other_workspace, "outsider@example.com")
    for caller in (client, other):
        assert (await caller.post(f"{API}/ask", json=QUESTION)).status_code == 200
        assert (await caller.post(f"{API}/ask", json=QUESTION)).status_code == 429


async def test_total_limit_covers_all_workspaces(
    client,
    sign_in,
    other_workspace,
    add_document,
    policy,
    configure,
):
    configure(daily_questions_total=1)
    await add_document("Annual leave is 30 days.", "b.txt", other_workspace)
    other = await sign_in(other_workspace, "outsider@example.com")
    assert (await client.post(f"{API}/ask", json=QUESTION)).status_code == 200
    assert (await other.post(f"{API}/ask", json=QUESTION)).status_code == 429


async def test_refused_questions_do_not_use_the_allowance(
    client,
    configure,
    add_document,
):
    configure(daily_questions=1)
    for _ in range(3):
        assert code(await client.post(f"{API}/ask", json=QUESTION)) == (409, "no_documents")
    await add_document("Annual leave is 25 days.")
    assert (await client.post(f"{API}/ask", json=QUESTION)).status_code == 200


async def upload(client, content: bytes):
    return await client.post(f"{API}/documents", files={"file": ("a.txt", content)})


async def test_upload_limits(client, configure):
    configure(daily_uploads=2)
    assert (await upload(client, b"One.")).status_code == 202
    assert (await upload(client, b"One.")).status_code == 409  # a duplicate does not count
    assert (await upload(client, b"Two.")).status_code == 202
    assert code(await upload(client, b"Three.")) == (429, "daily_limit_reached")
    configure(uploads_per_hour=4)
    assert code(await upload(client, b"Four.")) == (429, "too_many_requests")


async def test_stored_document_limit_holds_in_parallel(client, configure):
    configure(max_documents=2)
    results = await asyncio.gather(*(upload(client, f"File {n}.".encode()) for n in range(5)))
    assert sorted(r.status_code for r in results) == [202, 202, 409, 409, 409]


async def test_clean_up_removes_only_expired_rows(client, sessions):
    async with sessions() as session, session.begin():
        session.add(
            UsageCounter(
                key="old", window_start=func.now(), count=1, expires_at=func.to_timestamp(0)
            )
        )
    await clean_up()
    async with sessions() as session:
        keys = (await session.scalars(select(UsageCounter.key))).all()
        assert "old" not in keys
        assert any(k.startswith("login") for k in keys)
        assert await session.scalar(select(func.count()).select_from(UserSession)) == 1
    async with sessions() as session, session.begin():
        await session.execute(update(UserSession).values(expires_at=func.to_timestamp(0)))
    await clean_up()
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(UserSession)) == 0


async def test_no_database_connection_is_held_while_answering(client, policy, app):
    held = []

    class Watching(FakeProvider):
        async def stream_text(self, *, instructions, prompt):
            held.append(get_engine().pool.checkedout())
            raise ProviderRateLimited
            yield ""

    app.dependency_overrides[deps.generator] = Watching
    for path in ("ask", "ask/stream"):
        await client.post(f"{API}/{path}", json=QUESTION)
    assert held == [0, 0]
