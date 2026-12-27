from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from app.api import chat, documents, health
from app.core.config import get_settings
from app.core.db import get_engine, get_sessionmaker
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import BodySizeLimitMiddleware, RequestContextMiddleware
from app.services.workspaces import ensure_local_workspace

_FORM_OVERHEAD_BYTES = 64 * 1024  # multipart boundaries and headers around the file


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async with get_sessionmaker()() as session:
        await ensure_local_workspace(session)
    yield
    await get_engine().dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(
        title="SpecSage API",
        description="Ask questions about your documents and get answers with citations.",
        version="0.1.0",
        lifespan=lifespan,
    )
    register_error_handlers(app)
    app.add_middleware(
        BodySizeLimitMiddleware, max_bytes=settings.max_upload_bytes + _FORM_OVERHEAD_BYTES
    )
    app.add_middleware(RequestContextMiddleware)  # added last, so it runs first

    app.include_router(health.router)
    api = APIRouter(prefix="/api/v1")
    api.include_router(documents.router)
    api.include_router(chat.router)
    app.include_router(api)
    return app
