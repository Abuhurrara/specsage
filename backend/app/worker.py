"""Document worker. Run with: python -m app.worker"""

import asyncio
import logging
import signal
import time

from app.core.config import get_settings
from app.core.db import get_engine, get_sessionmaker
from app.core.logging import configure_logging
from app.providers.factory import get_embedder, is_configured
from app.services.ingestion import Ingestion
from app.services.limits import HOUR, delete_expired

logger = logging.getLogger("app.worker")


async def clean_up() -> None:
    """Remove old counters, sessions and invitations. They already stopped working by then."""
    async with get_sessionmaker()() as session, session.begin():
        await delete_expired(session)


async def run() -> None:
    configure_logging(get_settings().log_level)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for name in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(name, stop.set)
    await work(stop)
    await get_engine().dispose()


async def work(stop: asyncio.Event) -> None:
    """Process documents until `stop` is set."""
    settings = get_settings()
    if not is_configured(settings):
        # Stay up so that documents wait in the queue until a key is added.
        logger.warning("worker_paused", extra={"reason": "the AI provider has no API key"})
        await stop.wait()
        return

    ingestion = Ingestion(get_sessionmaker(), get_embedder(), settings)
    logger.info("worker_started")
    next_clean_up = 0.0
    while not stop.is_set():
        try:
            if time.monotonic() >= next_clean_up:
                await clean_up()
                next_clean_up = time.monotonic() + HOUR
            worked = await ingestion.process_next()
        except Exception:  # for example, the database is restarting
            logger.exception("worker_error")
            worked = False
        if not worked:
            try:
                await asyncio.wait_for(stop.wait(), settings.worker_poll_seconds)
            except TimeoutError:
                continue
    logger.info("worker_stopped")


if __name__ == "__main__":
    asyncio.run(run())
