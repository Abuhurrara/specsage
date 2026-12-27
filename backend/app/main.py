from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, chat, documents, health, usage, workspaces
from app.core.config import get_settings
from app.core.db import get_engine
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import (
    BodySizeLimitMiddleware,
    OriginCheckMiddleware,
    RequestContextMiddleware,
)

_FORM_OVERHEAD_BYTES = 64 * 1024  # multipart boundaries and headers around the file


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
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
    app.add_middleware(OriginCheckMiddleware, allowed_origins=settings.frontend_origins)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.frontend_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    app.add_middleware(RequestContextMiddleware)  # added last, so it runs first

    app.include_router(health.router)
    api = APIRouter(prefix="/api/v1")
    api.include_router(auth.router)
    api.include_router(workspaces.me)
    api.include_router(workspaces.router)
    api.include_router(documents.router)
    api.include_router(chat.router)
    api.include_router(usage.router)
    app.include_router(api)
    return app
