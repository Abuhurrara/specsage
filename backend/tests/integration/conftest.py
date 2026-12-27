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
from app.models import Document, Workspace
from app.providers.fake import FakeProvider
from app.services.documents import create_document
from app.services.ingestion import Ingestion
from app.services.workspaces import LOCAL_WORKSPACE_ID, ensure_local_workspace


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
        await session.execute(text("TRUNCATE workspaces CASCADE"))
        await session.commit()
        await ensure_local_workspace(session)
    yield maker
    await get_engine().dispose()


@pytest.fixture
async def client(sessions):
    app = create_app()
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        client.app = app
        yield client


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
def add_document(sessions, make_ingestion):
    """Store a document and process it to the end."""

    async def add(
        content: str | bytes, name: str = "policy.txt", workspace_id=LOCAL_WORKSPACE_ID
    ) -> Document:
        data = content.encode() if isinstance(content, str) else content
        async with sessions() as session:
            document = await create_document(session, workspace_id, name, data)
        async with asyncio.timeout(60):
            while await make_ingestion().process_next():
                pass
        async with sessions() as session:
            return await session.scalar(select(Document).where(Document.id == document.id))

    return add
