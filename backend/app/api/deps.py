import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_sessionmaker
from app.providers.base import Embedder, Generator, ProviderError
from app.providers.factory import get_embedder, get_generator
from app.services.answering import Answering, provider_app_error
from app.services.workspaces import LOCAL_WORKSPACE_ID


async def get_session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


def get_workspace_id() -> uuid.UUID:
    """The workspace of the caller. Until sign-in exists there is a single local one."""
    return LOCAL_WORKSPACE_ID


def embedder() -> Embedder:
    try:
        return get_embedder()
    except ProviderError as exc:
        raise provider_app_error(exc) from exc


def generator() -> Generator:
    try:
        return get_generator()
    except ProviderError as exc:
        raise provider_app_error(exc) from exc


SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]
WorkspaceDep = Annotated[uuid.UUID, Depends(get_workspace_id)]


def get_answering(
    settings: SettingsDep,
    embedder: Annotated[Embedder, Depends(embedder)],
    generator: Annotated[Generator, Depends(generator)],
) -> Answering:
    return Answering(get_sessionmaker(), embedder, generator, settings)


AnsweringDep = Annotated[Answering, Depends(get_answering)]
