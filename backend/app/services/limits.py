"""Rate limits and daily limits, counted in PostgreSQL so that they hold across processes."""

import time
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import AppError
from app.models import Invitation, UsageCounter, UserSession

MINUTE, HOUR, DAY = 60, 3600, 86400


async def count_within(
    session: AsyncSession, key: str, limit: int, window_seconds: int
) -> int | None:
    """Count one event. Returns None when allowed, or the seconds until the window ends.

    The check and the increment are one statement, so parallel requests cannot slip past.
    """
    now = time.time()
    start = int(now // window_seconds) * window_seconds
    window_start = datetime.fromtimestamp(start, UTC)
    statement = insert(UsageCounter).values(
        key=key,
        window_start=window_start,
        count=1,
        expires_at=window_start + timedelta(seconds=window_seconds),
    )
    allowed = await session.scalar(
        statement.on_conflict_do_update(
            index_elements=[UsageCounter.key, UsageCounter.window_start],
            set_={"count": UsageCounter.count + 1},
            where=UsageCounter.count < limit,
        ).returning(UsageCounter.count)
    )
    return None if allowed is not None else max(1, round(start + window_seconds - now))


class RateLimiter:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def check(self, *rules: tuple[str, int, int]) -> None:
        """Each rule is (key, limit, window in seconds). Every attempt counts, even refused ones."""
        waits = []
        async with self._sessions() as session, session.begin():
            for rule in sorted(rules):  # a fixed order prevents deadlocks
                wait = await count_within(session, *rule)
                if wait is not None:
                    waits.append(wait)
        if waits:
            raise AppError(
                "too_many_requests",
                "Too many requests. Please wait a moment and try again.",
                HTTPStatus.TOO_MANY_REQUESTS,
                retry_after=max(waits),
            )


async def use_daily_allowance(session: AsyncSession, key: str, limit: int, message: str) -> None:
    """Count one use in the caller's transaction, so failed work does not use the allowance."""
    wait = await count_within(session, key, limit, DAY)
    if wait is not None:
        raise AppError(
            "daily_limit_reached", message, HTTPStatus.TOO_MANY_REQUESTS, retry_after=wait
        )


async def delete_expired(session: AsyncSession) -> None:
    for model in (UsageCounter, UserSession, Invitation):
        await session.execute(delete(model).where(model.expires_at < func.clock_timestamp()))
