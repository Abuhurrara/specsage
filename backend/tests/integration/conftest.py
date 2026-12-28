import asyncio
import uuid
from pathlib import Path

import httpx
import psycopg
import pytest
from alembic.config import Config
from sqlalchemy import make_url, select, text

from alembic import command
from app.core.config import get_settings
from app.core.db import get_engine, get_sessionmaker
from app.main import create_app
from app.models import Document, Membership, Role, User, Workspace
from app.providers.fake import FakeProvider
from app.services.access import Principal
from app.services.accounts import UserDatabase, UserManager
from app.services.documents import create_document
from app.services.ingestion import Ingestion

PASSWORD = "correct horse battery"


async def log_in(client, email, password=PASSWORD):
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 204, response.text
    client.headers["X-CSRF-Token"] = (await client.get("/api/v1/me")).json()["csrf_token"]


def code(response):
    return response.status_code, response.json()["error"]["code"]


def pytest_collection_modifyitems(items):
    for item in items:
        if "integration" in item.path.parts:
            item.add_marker(pytest.mark.integration)


@pytest.fixture(scope="session")
def database():
    url = make_url(get_settings().database_url)
    assert url.database and url.database.endswith("_test"), "refusing to clear a non-test database"
    admin = url.set(drivername="postgresql", database="postgres")
    with psycopg.connect(admin.render_as_string(hide_password=False), autocommit=True) as conn:
        if not conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", [url.database]
        ).fetchone():
            conn.execute(f'CREATE DATABASE "{url.database}"')
    root = Path(__file__).parents[2]
    command.upgrade(Config(str(root / "alembic.ini")), "head")


@pytest.fixture
async def sessions(database):
    maker = get_sessionmaker()
    async with maker() as session:
        await session.execute(text("TRUNCATE workspaces, users, usage_counters CASCADE"))
        await session.commit()
    yield maker
    await get_engine().dispose()


@pytest.fixture
async def workspace_id(sessions) -> uuid.UUID:
    async with sessions() as session:
        workspace = Workspace(name="Main")
        session.add(workspace)
        await session.commit()
        return workspace.id


@pytest.fixture
def app(sessions):
    return create_app()


@pytest.fixture
def configure(app):
    """Change settings for the routes, such as limits."""

    def configure(**changes):
        settings = get_settings().model_copy(update=changes)
        app.dependency_overrides[get_settings] = lambda: settings

    return configure


@pytest.fixture
async def new_client(app):
    """Open a browser-like client that keeps its own cookies."""
    clients = []

    def new_client(**options) -> httpx.AsyncClient:
        address = options.pop("address", "127.0.0.1")
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False, client=(address, 1234))
        client = httpx.AsyncClient(transport=transport, base_url="http://test", **options)
        client.app = app
        clients.append(client)
        return client

    yield new_client
    for client in clients:
        await client.aclose()


@pytest.fixture
def sign_in(new_client, sessions):
    """Create a person in a workspace and return a client that is signed in as them."""

    async def sign_in(workspace_id, email="owner@example.com", role=Role.OWNER):
        async with sessions() as session:
            manager = UserManager(UserDatabase(session))
            user = User(email=email, hashed_password=manager.password_helper.hash(PASSWORD))
            session.add(user)
            await session.flush()
            session.add(Membership(user_id=user.id, workspace_id=workspace_id, role=role))
            await session.commit()
        client = new_client()
        await log_in(client, email)
        client.user_id = user.id
        return client

    return sign_in


@pytest.fixture
async def client(sign_in, workspace_id):
    """The owner of the main workspace."""
    return await sign_in(workspace_id)


@pytest.fixture
def settings():
    return get_settings()


@pytest.fixture
def make_ingestion(sessions, settings):
    def make(embedder=None, **overrides) -> Ingestion:
        return Ingestion(
            sessions, embedder or FakeProvider(), settings.model_copy(update=overrides)
        )

    return make


@pytest.fixture
async def other_workspace(sessions) -> uuid.UUID:
    async with sessions() as session:
        workspace = Workspace(name="Other")
        session.add(workspace)
        await session.commit()
        return workspace.id


@pytest.fixture
def add_document(sessions, make_ingestion, settings, workspace_id):
    """Store a document and process it to the end."""

    async def add(
        content: str | bytes,
        name: str = "policy.txt",
        workspace_id=workspace_id,
        uploaded_by=None,
    ) -> Document:
        data = content.encode() if isinstance(content, str) else content
        async with sessions() as session:
            document = await create_document(
                session, Principal(workspace_id, uploaded_by), settings, name, data
            )
        async with asyncio.timeout(60):
            while await make_ingestion().process_next():
                pass
        async with sessions() as session:
            return await session.scalar(select(Document).where(Document.id == document.id))

    return add
