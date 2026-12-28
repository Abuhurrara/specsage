"""Rebuild vectors after changing the embedding model. Run with: python -m app.reindex"""

import asyncio

from app.core.config import get_settings
from app.core.db import get_engine, get_sessionmaker
from app.providers.factory import embedding_model_id
from app.services.ingestion import queue_reindex


async def run() -> None:
    model = embedding_model_id(get_settings())
    async with get_sessionmaker()() as session, session.begin():
        count = await queue_reindex(session, model)
    await get_engine().dispose()
    print(f"Queued {count} document(s) for re-indexing with {model}.")


if __name__ == "__main__":
    asyncio.run(run())
