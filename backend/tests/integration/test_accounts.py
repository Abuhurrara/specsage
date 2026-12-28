import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.admin import reset_password
from app.api import deps
from app.core.config import get_settings
from app.core.errors import AppError
from app.models import Invitation, Membership, Role, User, UserSession, Workspace
from tests.integration.conftest import PASSWORD, code, log_in

API = "/api/v1"
SARA = {"email": "Sara@Example.com", "password": PASSWORD, "workspace_name": "Sara Ltd"}


# Signing up and signing in


async def test_sign_up_creates_a_workspace_and_signs_in(new_client, sessions):
    client = new_client()
    response = await client.post(f"{API}/auth/register", json=SARA)
    assert response.status_code == 204
    me = (await client.get(f"{API}/me")).json()
    assert me["email"] == "sara@example.com"
    [workspace] = me["workspaces"]
    assert (workspace["name"], workspace["role"]) == ("Sara Ltd", "owner")
    assert me["active_workspace_id"] == workspace["id"]
    async with sessions() as session:
        user = await session.scalar(select(User))
    assert user.hashed_password.startswith("$argon2id$")
    assert not user.is_superuser


async def test_missing_ai_key_is_reported(client, configure):
    assert (await client.get(f"{API}/me")).json()["ai_configured"] is True
    configure(ai_provider="gemini", embedding_provider=None, gemini_api_key=None)
    assert (await client.get(f"{API}/me")).json()["ai_configured"] is False


async def test_session_cookie_is_protected(new_client, sessions):
    response = await new_client().post(f"{API}/auth/register", json=SARA)
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    production = deps._cookie_transport(
        get_settings().model_copy(update={"environment": "production"})
    )
    assert production.cookie_secure
    assert production.cookie_name.startswith("__Host-")
    token = response.cookies["specsage_session"]
    async with sessions() as session:
        stored = await session.scalar(select(UserSession.token_hash))
    assert token not in stored


@pytest.mark.parametrize(
    ("change", "status", "error"),
    [
        ({"password": "short"}, 422, "weak_password"),
        ({"password": "aaaaaaaaaaaaaaaa"}, 422, "weak_password"),
        ({"password": "sara@example.com"}, 422, "weak_password"),
        ({"password": "x" * 129}, 422, "invalid_request"),
        ({"password": "\ud800" * 12}, 422, "invalid_request"),
        ({"email": "not-an-email"}, 422, "invalid_request"),
        ({"workspace_name": " \u200b "}, 422, "invalid_request"),
    ],
)
async def test_bad_sign_ups(new_client, change, status, error):
    response = await new_client().post(
        f"{API}/auth/register",
        content=json.dumps({**SARA, **change}),
        headers={"content-type": "application/json"},
    )
    assert code(response) == (status, error)
    assert "xxxx" not in response.text


async def test_one_account_per_email(new_client):
    bodies = [SARA, {**SARA, "email": "sara@example.com"}]
    responses = await asyncio.gather(
        *(new_client().post(f"{API}/auth/register", json=body) for body in bodies)
    )
    assert sorted(r.status_code for r in responses) == [204, 409]


async def test_sign_up_can_be_switched_off(new_client, configure):
    configure(signup_enabled=False)
    response = await new_client().post(f"{API}/auth/register", json=SARA)
    assert code(response) == (403, "signup_disabled")


async def test_wrong_password_and_unknown_account_look_the_same(client, new_client):
    attempts = [
        await new_client().post(f"{API}/auth/login", json={"email": email, "password": "wrong"})
        for email in ("owner@example.com", "nobody@example.com")
    ]
    assert [code(r) for r in attempts] == [(401, "invalid_credentials")] * 2
    assert attempts[0].json()["error"]["message"] == attempts[1].json()["error"]["message"]


async def test_sign_out(client):
    token = client.cookies["specsage_session"]
    assert (await client.post(f"{API}/auth/logout")).status_code == 204
    client.cookies.set("specsage_session", token)
    assert code(await client.get(f"{API}/me")) == (401, "not_signed_in")


async def test_expired_sessions_and_disabled_accounts(client, sessions):
    async def change(statement):
        async with sessions() as session, session.begin():
            await session.execute(statement)

    past = datetime.now(UTC) - timedelta(seconds=1)
    future = datetime.now(UTC) + timedelta(days=1)
    await change(update(UserSession).values(expires_at=past))
    assert (await client.get(f"{API}/documents")).status_code == 401
    await change(update(UserSession).values(expires_at=future))
    assert (await client.get(f"{API}/documents")).status_code == 200
    await change(update(User).values(is_active=False))
    assert (await client.get(f"{API}/documents")).status_code == 401
    body = {"email": "owner@example.com", "password": PASSWORD}
    assert code(await client.post(f"{API}/auth/login", json=body)) == (401, "invalid_credentials")


async def test_changing_the_password_signs_out_other_browsers(client, new_client):
    other = new_client()
    await log_in(other, "owner@example.com")
    wrong = {"current_password": "wrong", "new_password": "another good one"}
    assert (await client.post(f"{API}/auth/password", json=wrong)).status_code == 401
    assert (await other.get(f"{API}/me")).status_code == 200

    right = {"current_password": PASSWORD, "new_password": "another good one"}
    assert (await client.post(f"{API}/auth/password", json=right)).status_code == 204
    assert (await client.get(f"{API}/me")).status_code == 200
    assert (await other.get(f"{API}/me")).status_code == 401
    await log_in(new_client(), "owner@example.com", "another good one")


async def test_administrator_can_reset_a_password(client, new_client):
    await reset_password("OWNER@example.com", "set by the admin")
    assert (await client.get(f"{API}/me")).status_code == 401
    await log_in(new_client(), "owner@example.com", "set by the admin")
    with pytest.raises(AppError, match="No account"):
        await reset_password("nobody@example.com", "set by the admin")


# Requests from other websites


@pytest.mark.parametrize(
    ("headers", "allowed"),
    [
        ({"Origin": "https://evil.example"}, False),
        ({"Origin": "null"}, False),
        ({"Origin": "http://localhost:3000.evil.example"}, False),
        ({"Sec-Fetch-Site": "cross-site"}, False),
        ({"Origin": "http://localhost:3000"}, True),
        ({"Sec-Fetch-Site": "same-origin"}, True),
        ({}, True),
    ],
)
async def test_other_websites_cannot_send_requests(client, new_client, headers, allowed):
    login = {"email": "owner@example.com", "password": PASSWORD}
    response = await new_client().post(f"{API}/auth/login", json=login, headers=headers)
    assert response.status_code == (204 if allowed else 403)
    # Even with a stolen CSRF token, the origin is still checked.
    response = await client.patch(f"{API}/workspace", json={"name": "New"}, headers=headers)
    assert response.status_code == (204 if allowed else 403)


async def test_csrf_token_belongs_to_one_session(client, sign_in, other_workspace):
    other = await sign_in(other_workspace, "outsider@example.com")
    stolen = {"X-CSRF-Token": other.headers["X-CSRF-Token"]}
    response = await client.patch(f"{API}/workspace", json={"name": "New"}, headers=stolen)
    assert code(response) == (403, "csrf_failed")


async def test_cors_allows_only_the_frontend(client):
    allowed = await client.get(f"{API}/me", headers={"Origin": "http://localhost:3000"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert allowed.headers["access-control-allow-credentials"] == "true"
    assert allowed.headers["cache-control"] == "no-store"
    foreign = await client.get(f"{API}/me", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in foreign.headers
    preflight = await client.options(
        f"{API}/documents",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert preflight.status_code == 400


# Members and invitations


async def invite(client, **body):
    response = await client.post(f"{API}/workspace/invitations", json=body)
    assert response.status_code == 201
    return response.json()


async def test_joining_by_invitation(client, new_client, configure, workspace_id):
    configure(signup_enabled=False)
    invitation = await invite(client)
    assert "token" not in (await client.get(f"{API}/workspace/invitations")).json()[0]

    joiner = new_client()
    body = {**SARA, "invitation_token": invitation["token"]}
    assert (await joiner.post(f"{API}/auth/register", json=body)).status_code == 204
    me = (await joiner.get(f"{API}/me")).json()
    assert [(w["id"], w["role"]) for w in me["workspaces"]] == [(str(workspace_id), "member")]

    second = {**body, "email": "ali@example.com"}
    response = await new_client().post(f"{API}/auth/register", json=second)
    assert code(response) == (404, "invalid_invitation")
    login = {"email": "ali@example.com", "password": PASSWORD}
    failed = await new_client().post(f"{API}/auth/login", json=login)
    assert failed.status_code == 401, "a refused sign-up must not leave an account behind"


async def test_existing_user_joins_and_switches(client, sign_in, other_workspace, workspace_id):
    visitor = await sign_in(other_workspace, "visitor@example.com")
    token = (await invite(client, role="owner"))["token"]
    accept = f"{API}/invitations/accept"
    assert (await visitor.post(accept, json={"token": token})).status_code == 204
    me = (await visitor.get(f"{API}/me")).json()
    assert me["active_workspace_id"] == str(workspace_id)
    assert len(me["workspaces"]) == 2

    again = (await invite(client))["token"]
    assert code(await visitor.post(accept, json={"token": again})) == (409, "already_member")
    choice = {"workspace_id": str(other_workspace)}
    assert (await visitor.put(f"{API}/me/workspace", json=choice)).status_code == 204
    me = (await visitor.get(f"{API}/me")).json()
    assert me["active_workspace_id"] == str(other_workspace)


async def test_invitation_works_once_even_in_parallel(client, sign_in, other_workspace, sessions):
    visitors = [await sign_in(other_workspace, f"v{n}@example.com") for n in range(4)]
    token = (await invite(client))["token"]
    responses = await asyncio.gather(
        *(v.post(f"{API}/invitations/accept", json={"token": token}) for v in visitors)
    )
    assert sorted(r.status_code for r in responses) == [204, 404, 404, 404]


async def test_expired_and_deleted_invitations(client, sign_in, other_workspace, sessions):
    visitor = await sign_in(other_workspace, "visitor@example.com")
    deleted = await invite(client)
    url = f"{API}/workspace/invitations/{deleted['id']}"
    assert (await client.delete(url)).status_code == 204
    expired = await invite(client)
    async with sessions() as session, session.begin():
        await session.execute(update(Invitation).values(expires_at=datetime.now(UTC)))
    for token in (deleted["token"], expired["token"], "guess"):
        response = await visitor.post(f"{API}/invitations/accept", json={"token": token})
        assert code(response) == (404, "invalid_invitation")


async def test_removed_member_loses_access_at_once(client, sign_in, workspace_id):
    member = await sign_in(workspace_id, "member@example.com", Role.MEMBER)
    assert (await member.get(f"{API}/documents")).status_code == 200
    url = f"{API}/workspace/members/{member.user_id}"
    assert (await client.delete(url)).status_code == 204
    assert code(await member.get(f"{API}/documents")) == (403, "no_workspace")
    assert (await member.get(f"{API}/me")).json()["workspaces"] == []


async def test_role_changes_apply_at_once(client, sign_in, workspace_id):
    member = await sign_in(workspace_id, "member@example.com", Role.MEMBER)
    url = f"{API}/workspace/members/{member.user_id}"
    assert (await member.get(f"{API}/workspace/api-keys")).status_code == 403
    assert (await client.patch(url, json={"role": "owner"})).status_code == 204
    assert (await member.get(f"{API}/workspace/api-keys")).status_code == 200
    assert (await client.patch(url, json={"role": "admin"})).status_code == 422


async def test_member_can_leave(client, sign_in, workspace_id):
    member = await sign_in(workspace_id, "member@example.com", Role.MEMBER)
    url = f"{API}/workspace/members/{member.user_id}"
    assert (await member.delete(url)).status_code == 204
    assert len((await client.get(f"{API}/workspace/members")).json()) == 1


async def test_a_workspace_always_keeps_an_owner(client, sign_in, workspace_id, sessions):
    url = f"{API}/workspace/members"
    demote = await client.patch(f"{url}/{client.user_id}", json={"role": "member"})
    assert code(demote) == (409, "last_owner")
    assert code(await client.delete(f"{url}/{client.user_id}")) == (409, "last_owner")

    second = await sign_in(workspace_id, "second@example.com", Role.OWNER)
    await asyncio.gather(
        client.delete(f"{url}/{second.user_id}"), second.delete(f"{url}/{client.user_id}")
    )
    async with sessions() as session:
        owners = await session.scalars(
            select(Membership).where(
                Membership.workspace_id == workspace_id, Membership.role == Role.OWNER
            )
        )
        assert len(owners.all()) == 1


async def test_rename_workspace(client, sessions, workspace_id, other_workspace):
    assert (await client.patch(f"{API}/workspace", json={"name": " New  name "})).status_code == 204
    async with sessions() as session:
        names = {w.id: w.name for w in await session.scalars(select(Workspace))}
    assert names == {workspace_id: "New name", other_workspace: "Other"}
