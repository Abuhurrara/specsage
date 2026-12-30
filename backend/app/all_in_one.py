"""API and document worker in one process. Run with: python -m app.all_in_one

For hosts that offer a single small service. It applies the migrations and loads everything
only once, so it starts much faster than separate programs. Docker Compose runs them separately.
"""

import asyncio
import os
import signal
from pathlib import Path

import uvicorn
from alembic.config import Config

from alembic import command
from app.core.db import get_engine
from app.main import create_app
from app.worker import work

_ALEMBIC_INI = Path(__file__).parent.parent / "alembic.ini"


async def serve(port: int) -> None:
    stop = asyncio.Event()
    # uvicorn listens for the same signals and closes its connections by itself.
    for name in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(name, stop.set)
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(),
            host="0.0.0.0",  # noqa: S104 - reachable from outside the container
            port=port,
            access_log=False,
            proxy_headers=False,
        )
    )

    def stop_server(_: asyncio.Task[None]) -> None:
        # If the worker ever fails, end the process as well, so that the host restarts both.
        server.should_exit = True

    worker = asyncio.create_task(work(stop))
    worker.add_done_callback(stop_server)
    try:
        await server.serve()
    finally:
        stop.set()
        await worker
        await get_engine().dispose()


if __name__ == "__main__":
    command.upgrade(Config(str(_ALEMBIC_INI)), "head")
    asyncio.run(serve(int(os.environ.get("PORT", "8000"))))
