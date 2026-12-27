"""One workspace must never reach another's data, and no route may be left unprotected.

The routes come from the application's own API description, so a new route that is not
protected, or not covered here, fails these tests.
"""

import itertools
import re

import pytest
from sqlalchemy import func, select

from app.main import create_app
from app.models import (
    ApiKey,
    Conversation,
    Document,
    DocumentChunk,
    Invitation,
    Membership,
    Message,
    Role,
    Workspace,
)

SECRET = "Project Falcon has a budget of 7431 dirhams."
QUESTION = "What is the budget of Project Falcon?"
ANY_ID = "00000000-0000-4000-8000-00000000abcd"

ROUTES = [
    (method.upper(), path)
    for path, operations in create_app().openapi()["paths"].items()
    for method in operations
]
PUBLIC = {("GET", "/health"), ("POST", "/api/v1/auth/register"), ("POST", "/api/v1/auth/login")}
PRIVATE = [route for route in ROUTES if route not in PUBLIC]
READ_ONLY = {  # everything an API key may do
    ("GET", "/api/v1/documents"),
    ("GET", "/api/v1/documents/{document_id}"),
    ("GET", "/api/v1/documents/{document_id}/file"),
    ("GET", "/api/v1/documents/{document_id}/passages/{passage_id}"),
    ("POST", "/api/v1/ask"),
    ("POST", "/api/v1/ask/stream"),
    ("POST", "/api/v1/search"),
    ("GET", "/api/v1/conversations"),
    ("GET", "/api/v1/conversations/{conversation_id}"),
    ("DELETE", "/api/v1/conversations/{conversation_id}"),
}
OWNER_ONLY = {
    (method, path)
    for method, path in PRIVATE
    if path.startswith("/api/v1/workspace")
    and (method, path)
    not in {
        ("GET", "/api/v1/workspace/members"),
        ("DELETE", "/api/v1/workspace/members/{user_id}"),  # members may leave
    }
}
BODIES = {
    "/api/v1/ask": {"question": QUESTION},
    "/api/v1/ask/stream": {"question": QUESTION},
    "/api/v1/search": {"query": QUESTION},
    "/api/v1/auth/password": {"current_password": "x", "new_password": "y"},
    "/api/v1/me/workspace": {"workspace_id": ANY_ID},
    "/api/v1/invitations/accept": {"token": "x"},
    "/api/v1/workspace": {"name": "Taken over"},
    "/api/v1/workspace/members/{user_id}": {"role": "member"},
    "/api/v1/messages/{message_id}/feedback": {"feedback": "unhelpful"},
    "/api/v1/workspace/invitations": {"role": "member"},
    "/api/v1/workspace/api-keys": {"name": "x"},
}


def label(route):
    return " ".join(route)


async def call(client, method, path, ids=None, **options):
    url = re.sub(r"\{(\w+)\}", lambda m: str((ids or {}).get(m.group(1), ANY_ID)), path)
    if (method, path) == ("POST", "/api/v1/documents"):
        options["files"] = {"file": ("new.txt", b"A new file.")}
    elif method in ("POST", "PUT", "PATCH") and path in BODIES:
        options["json"] = BODIES[path]
    return await client.request(method, url, **options)


async def make_api_key(client):
    response = await client.post("/api/v1/workspace/api-keys", json={"name": "Integration"})
    assert response.status_code == 201
    return response.json()


@pytest.fixture
async def outsider(sign_in, other_workspace):
    """The owner of a different workspace."""
    return await sign_in(other_workspace, "outsider@example.com")


@pytest.fixture
async def victim(client, add_document):
    """One of everything in the main workspace, with the ids that an attacker would need."""
    document = await add_document(SECRET, "falcon.txt")
    answer = (await client.post("/api/v1/ask", json={"question": QUESTION})).json()
    assert "7431" in answer["answer"]
    invitation = (await client.post("/api/v1/workspace/invitations", json={})).json()
    return {
        "document_id": document.id,
        "passage_id": answer["citations"][0]["chunk_id"],
        "conversation_id": answer["conversation_id"],
        "message_id": answer["message_id"],
        "user_id": client.user_id,
        "invitation_id": invitation["id"],
        "key_id": (await make_api_key(client))["id"],
    }


async def snapshot(sessions, workspace_id):
    """Everything in a workspace that an attacker could change."""
    async with sessions() as session:
        counts = [
            await session.scalar(
                select(func.count()).select_from(model).where(model.workspace_id == workspace_id)
            )
            for model in (Document, DocumentChunk, Conversation, Message, Membership, Invitation)
        ]
        name = await session.scalar(select(Workspace.name).where(Workspace.id == workspace_id))
        roles = await session.scalars(
            select(Membership.role).where(Membership.workspace_id == workspace_id)
        )
        revoked = await session.scalars(
            select(ApiKey.revoked_at).where(ApiKey.workspace_id == workspace_id)
        )
        feedback = await session.scalars(
            select(Message.feedback).where(Message.workspace_id == workspace_id)
        )
        return counts, feedback.all(), name, roles.all(), revoked.all()


# Every route


def test_no_route_is_missing_from_the_api_description():
    """The tests below read the description, so a hidden route would escape them."""

    def walk(routes):
        for route in routes:
            router = getattr(route, "original_router", None)
            if router:
                yield from walk(router.routes)
            else:
                yield route.path, getattr(route, "include_in_schema", False)

    routes = list(walk(create_app().routes))
    assert len(routes) > len(ROUTES)
    hidden = {path for path, described in routes if not described}
    assert hidden == {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}


@pytest.mark.parametrize("route", PRIVATE, ids=label)
async def test_needs_sign_in(new_client, route):
    response = await call(new_client(), *route)
    assert (response.status_code, response.json()["error"]["code"]) == (401, "not_signed_in")


async def test_changes_need_the_csrf_token(client):
    del client.headers["X-CSRF-Token"]
    changes = [route for route in PRIVATE if route[0] != "GET"]
    assert len(changes) > 10
    for route in changes:
        for headers in ({}, {"X-CSRF-Token": "0" * 64}, {"X-CSRF-Token": "é".encode()}):
            response = await call(client, *route, headers=headers)
            assert response.json()["error"]["code"] == "csrf_failed", (route, headers)
            assert response.status_code == 403


async def test_api_keys_are_read_only(client, new_client):
    key = (await make_api_key(client))["key"]
    integration = new_client(headers={"Authorization": f"Bearer {key}"})
    allowed = {
        route
        for route in PRIVATE
        if (await call(integration, *route)).status_code not in (401, 403)
    }
    assert allowed == READ_ONLY


def test_api_description_shows_where_keys_work():
    paths = create_app().openapi()["paths"]
    described = {
        (m, p) for m, p in ROUTES if {"API key": []} in paths[p][m.lower()].get("security", [])
    }
    assert described == READ_ONLY


async def test_members_cannot_use_owner_routes(client, sign_in, workspace_id, sessions):
    member = await sign_in(workspace_id, "member@example.com", Role.MEMBER)
    before = await snapshot(sessions, workspace_id)
    assert len(OWNER_ONLY) == 8
    for route in OWNER_ONLY:
        response = await call(member, *route, ids={"user_id": client.user_id})
        assert (response.status_code, response.json()["error"]["code"]) == (403, "not_allowed")
    kick = await member.delete(f"/api/v1/workspace/members/{client.user_id}")
    assert kick.status_code == 403
    assert await snapshot(sessions, workspace_id) == before


# Every route that takes an id, called from another workspace


async def test_ids_from_another_workspace_do_not_exist(
    victim, outsider, new_client, sessions, workspace_id
):
    routes = [route for route in PRIVATE if "{" in route[1]]
    names = set(itertools.chain(*(re.findall(r"\{(\w+)\}", path) for _, path in routes)))
    assert names == victim.keys(), "add the new kind of id to the victim fixture"

    key = (await make_api_key(outsider))["key"]
    integration = new_client(headers={"Authorization": f"Bearer {key}"})
    before = await snapshot(sessions, workspace_id)
    for route in routes:
        response = await call(outsider, *route, ids=victim)
        assert response.status_code == 404, route
        assert "7431" not in response.text
        if route in READ_ONLY:
            assert (await call(integration, *route, ids=victim)).status_code == 404, route
    assert await snapshot(sessions, workspace_id) == before


async def test_lists_never_show_another_workspace(victim, outsider, client):
    lists = [path for method, path in PRIVATE if method == "GET" and "{" not in path]
    hidden = [str(value) for value in victim.values()] + ["falcon", "owner@example.com"]
    seen_by_owner = ""
    for path in lists:
        response = await outsider.get(path)
        assert response.status_code == 200, path
        assert [value for value in hidden if value in response.text.lower()] == [], path
        seen_by_owner += (await client.get(path)).text.lower()
    # The same check finds these values for the owner, so it is able to detect a leak.
    missing = {value for value in hidden if value not in seen_by_owner}
    assert missing == {str(victim["passage_id"]), victim["message_id"]}


@pytest.mark.parametrize("path", ["/api/v1/ask", "/api/v1/ask/stream"])
async def test_answers_never_use_another_workspace(
    victim, outsider, new_client, add_document, other_workspace, path
):
    await add_document(
        "Project Canteen has a budget of 20 dirhams.", "canteen.txt", other_workspace
    )
    key = (await make_api_key(outsider))["key"]
    for caller in (outsider, new_client(headers={"Authorization": f"Bearer {key}"})):
        response = await caller.post(path, json={"question": QUESTION})
        assert response.status_code == 200
        assert "canteen" in response.text
        assert "7431" not in response.text
        assert "falcon.txt" not in response.text


async def test_ids_in_the_body_from_another_workspace(victim, outsider, workspace_id):
    for path in ("/api/v1/ask", "/api/v1/ask/stream"):
        body = {"question": QUESTION, "conversation_id": victim["conversation_id"]}
        assert (await outsider.post(path, json=body)).status_code == 404, path
    switch = await outsider.put("/api/v1/me/workspace", json={"workspace_id": str(workspace_id)})
    assert switch.status_code == 404
    assert (await outsider.get("/api/v1/documents")).json()["total"] == 0


async def test_same_file_in_two_workspaces(client, outsider):
    """A duplicate warning must not reveal what another workspace has uploaded."""
    for caller in (client, outsider):
        response = await caller.post(
            "/api/v1/documents", files={"file": ("a.txt", b"Same content.")}
        )
        assert response.status_code == 202


# Inside one workspace


async def test_chats_are_private_to_their_author(victim, client, sign_in, new_client, workspace_id):
    colleague = await sign_in(workspace_id, "colleague@example.com", Role.OWNER)
    key = (await make_api_key(client))["key"]
    integration = new_client(headers={"Authorization": f"Bearer {key}"})
    url = f"/api/v1/conversations/{victim['conversation_id']}"
    for other in (colleague, integration):
        assert (await other.get("/api/v1/documents")).json()["total"] == 1
        assert (await other.get("/api/v1/conversations")).json() == []
        assert (await other.get(url)).status_code == 404
        assert (await other.delete(url)).status_code == 404
        body = {"question": QUESTION, "conversation_id": victim["conversation_id"]}
        assert (await other.post("/api/v1/ask", json=body)).status_code == 404

    own = (await integration.post("/api/v1/ask", json={"question": QUESTION})).json()
    assert (await client.get(f"/api/v1/conversations/{own['conversation_id']}")).status_code == 404


async def test_members_delete_only_their_own_documents(client, sign_in, workspace_id, add_document):
    member = await sign_in(workspace_id, "member@example.com", Role.MEMBER)
    theirs = await add_document("Written by the member.", "a.txt", uploaded_by=member.user_id)
    other = await add_document("Written by the owner.", "b.txt", uploaded_by=client.user_id)
    assert (await member.delete(f"/api/v1/documents/{other.id}")).status_code == 403
    assert (await member.delete(f"/api/v1/documents/{theirs.id}")).status_code == 204
    assert (await client.delete(f"/api/v1/documents/{other.id}")).status_code == 204
