"""Document worker. Run with: python -m app.worker"""

import asyncio
import logging
import signal

from app.core.config import get_settings
from app.core.db import get_engine, get_sessionmaker
from app.core.logging import configure_logging
from app.providers.factory import get_embedder, is_configured
from app.services.ingestion import Ingestion

logger = logging.getLogger("app.worker")


async def run() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for name in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(name, stop.set)

    if not is_configured(settings):
        # Stay up so that documents wait in the queue until a key is added.
        logger.warning("worker_paused", extra={"reason": "the AI provider has no API key"})
        await stop.wait()
        return

    ingestion = Ingestion(get_sessionmaker(), get_embedder(), settings)
    logger.info("worker_started")
    while not stop.is_set():
        try:
            worked = await ingestion.process_next()
        except Exception:  # for example, the database is restarting
            logger.exception("worker_error")
            worked = False
        if not worked:
            try:
                await asyncio.wait_for(stop.wait(), settings.worker_poll_seconds)
            except TimeoutError:
                continue
    await get_engine().dispose()
    logger.info("worker_stopped")


if __name__ == "__main__":
    asyncio.run(run())
