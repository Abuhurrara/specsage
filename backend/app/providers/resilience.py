"""Pacing and limited retries with backoff, shared by all providers."""

import asyncio
import logging
import random
import time
from collections.abc import AsyncIterator, Awaitable, Callable

from app.providers.base import ProviderError, ProviderTimeout

logger = logging.getLogger(__name__)

_BASE_DELAY = 1.0
_MAX_DELAY = 20.0


class Pacer:
    """Spread calls out so that a free tier's per-minute limit is not hit in bursts."""

    def __init__(self, requests_per_minute: int) -> None:
        self._interval = 60 / requests_per_minute if requests_per_minute else 0.0
        self._next = 0.0

    async def wait(self) -> None:
        if not self._interval:
            return
        now = time.monotonic()
        slot = max(now, self._next)
        self._next = slot + self._interval
        await asyncio.sleep(slot - now)


class Resilience:
    def __init__(self, *, timeout: float, max_attempts: int, pacer: Pacer) -> None:
        self._timeout = timeout
        self._max_attempts = max_attempts
        self._pacer = pacer

    async def call[T](self, operation: str, request: Callable[[], Awaitable[T]]) -> T:
        attempt = 1
        while True:
            await self._pacer.wait()
            try:
                async with asyncio.timeout(self._timeout):
                    return await request()
            except TimeoutError:
                error: ProviderError = ProviderTimeout(operation)
            except ProviderError as exc:
                error = exc
            await self._back_off(operation, error, attempt)
            attempt += 1

    async def stream(
        self, operation: str, request: Callable[[], AsyncIterator[str]]
    ) -> AsyncIterator[str]:
        """Retry only until the first piece of text; after that the user has seen it."""
        attempt = 1
        while True:
            await self._pacer.wait()
            started = False
            pieces = request()
            try:
                while True:
                    try:
                        # The limit applies to each wait, not to the whole answer.
                        async with asyncio.timeout(self._timeout):
                            piece = await anext(pieces)
                    except StopAsyncIteration:
                        return
                    started = True
                    yield piece
            except TimeoutError:
                error: ProviderError = ProviderTimeout(operation)
            except ProviderError as exc:
                error = exc
            finally:
                if close := getattr(pieces, "aclose", None):
                    await close()
            if started:
                raise error
            await self._back_off(operation, error, attempt)
            attempt += 1

    async def _back_off(self, operation: str, error: ProviderError, attempt: int) -> None:
        delay = min(_BASE_DELAY * 2 ** (attempt - 1), _MAX_DELAY) * random.uniform(0.75, 1.25)  # noqa: S311
        if error.retry_after is not None:
            delay = max(delay, error.retry_after)
        give_up = not error.retryable or attempt >= self._max_attempts or delay > _MAX_DELAY * 1.25
        logger.warning(
            "ai_call_failed",
            extra={
                "operation": operation,
                "error_code": error.code,
                "attempt": attempt,
                "retry_in": None if give_up else round(delay, 1),
            },
        )
        if give_up:
            raise error
        await asyncio.sleep(delay)
