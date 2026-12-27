"""Background processing of uploaded documents.

The document row is the job. A worker takes a lease on it, and every later write checks that
the lease is still held, so a deleted document or a second worker can never cause mixed results.
Progress is saved after each batch, so a retry continues where the last attempt stopped.
"""

import asyncio
import logging
import uuid
from datetime import timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.models import Document, DocumentChunk, DocumentFile, DocumentStatus
from app.providers.base import Embedder, PassageInput, ProviderError, ProviderRateLimited
from app.rag.chunking import Chunk, chunk_blocks
from app.rag.parsing import DocumentError, FileType
from app.rag.retrieval import search_vector
from app.services.sandbox import parse_isolated

logger = logging.getLogger(__name__)

_MAX_ATTEMPTS = 5
_MAX_RATE_LIMITED_ATTEMPTS = 40  # with hourly retries, enough to outlast a daily quota
_FIRST_DELAY = 30
_MAX_DELAY = 3600


class _LeaseLost(Exception):
    """The document was deleted, or another worker took over."""


class Ingestion:
    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], embedder: Embedder, settings: Settings
    ) -> None:
        self._sessions = sessions
        self._embedder = embedder
        self._settings = settings

    async def process_next(self) -> bool:
        """Process one waiting document. Returns False when there is nothing to do."""
        claimed = await self._claim()
        if claimed is None:
            return False
        document, token = claimed
        log = {"document_id": str(document.id), "attempt": document.attempts}
        try:
            await self._process(document, token)
            logger.info("document_ready", extra=log)
        except _LeaseLost:
            logger.info("document_abandoned", extra=log)
        except DocumentError as exc:
            logger.info("document_failed", extra={**log, "error_code": exc.code})
            await self._fail(document.id, token, exc.code, exc.message)
        except ProviderError as exc:
            await self._retry_or_fail(document, token, exc.code, exc.message, exc)
        except Exception as exc:
            logger.exception("document_error", extra=log)
            message = "The document could not be processed because of an internal error."
            await self._retry_or_fail(document, token, "processing_failed", message, exc)
        return True

    async def _claim(self) -> tuple[Document, uuid.UUID] | None:
        now = func.clock_timestamp()
        async with self._sessions() as session, session.begin():
            document = await session.scalar(
                select(Document)
                .where(
                    or_(
                        and_(
                            Document.status == DocumentStatus.QUEUED,
                            Document.next_attempt_at <= now,
                        ),
                        # The previous worker stopped without finishing.
                        and_(
                            Document.status == DocumentStatus.PROCESSING,
                            Document.lease_expires_at < now,
                        ),
                    )
                )
                .order_by(Document.next_attempt_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if document is None:
                return None
            token = uuid.uuid4()
            document.status = DocumentStatus.PROCESSING
            document.attempts += 1
            document.lease_token = token
            document.lease_expires_at = now + timedelta(seconds=self._settings.worker_lease_seconds)
            await session.flush()
            await session.refresh(document)
        return document, token

    async def _process(self, document: Document, token: uuid.UUID) -> None:
        if document.attempts > _MAX_ATTEMPTS and document.error_code != ProviderRateLimited.code:
            # A file that kills the worker never reaches the normal error handling.
            raise DocumentError("processing_failed", "The document could not be processed.")

        async with self._sessions() as session:
            has_chunks = await session.scalar(
                select(DocumentChunk.id).where(DocumentChunk.document_id == document.id).limit(1)
            )
        if not has_chunks:
            await self._store_chunks(document, token)
        elif document.embedding_model != self._embedder.model_id:
            async with self._sessions() as session, session.begin():
                await self._hold(
                    session, document.id, token, embedding_model=self._embedder.model_id
                )
                await session.execute(
                    update(DocumentChunk)
                    .where(DocumentChunk.document_id == document.id)
                    .values(embedding=None)
                )

        while await self._embed_batch(document, token):
            pass

        async with self._sessions() as session, session.begin():
            await self._hold(
                session,
                document.id,
                token,
                status=DocumentStatus.READY,
                attempts=0,
                error_code=None,
                error_message=None,
                lease_token=None,
                lease_expires_at=None,
                processed_at=func.clock_timestamp(),
            )

    async def _store_chunks(self, document: Document, token: uuid.UUID) -> None:
        async with self._sessions() as session:
            data = await session.scalar(
                select(DocumentFile.content).where(DocumentFile.document_id == document.id)
            )
        if data is None:
            raise _LeaseLost
        parsed = await asyncio.to_thread(
            parse_isolated,
            data,
            cast(FileType, document.file_type),
            max_pages=self._settings.max_pages,
            max_chars=self._settings.max_document_chars,
            timeout=self._settings.parse_timeout_seconds,
        )
        chunks: list[Chunk] = chunk_blocks(
            parsed.blocks,
            max_chars=self._settings.chunk_max_chars,
            overlap_chars=self._settings.chunk_overlap_chars,
        )
        async with self._sessions() as session, session.begin():
            await self._hold(
                session,
                document.id,
                token,
                page_count=parsed.page_count,
                embedding_model=self._embedder.model_id,
            )
            session.add_all(
                DocumentChunk(
                    document_id=document.id,
                    workspace_id=document.workspace_id,
                    position=position,
                    content=chunk.content,
                    page=chunk.page,
                    section=chunk.section,
                    search=search_vector(chunk.content, chunk.section),
                )
                for position, chunk in enumerate(chunks)
            )

    async def _embed_batch(self, document: Document, token: uuid.UUID) -> bool:
        async with self._sessions() as session:
            chunks = list(
                await session.scalars(
                    select(DocumentChunk)
                    .where(
                        DocumentChunk.document_id == document.id, DocumentChunk.embedding.is_(None)
                    )
                    .order_by(DocumentChunk.position)
                    .limit(self._settings.embedding_batch_size)
                )
            )
        if not chunks:
            return False
        vectors = await self._embedder.embed_passages(
            [
                PassageInput(
                    title=" - ".join(part for part in (document.name, chunk.section) if part),
                    text=chunk.content,
                )
                for chunk in chunks
            ]
        )
        async with self._sessions() as session, session.begin():
            # Progress was made, so earlier failures no longer count.
            await self._hold(session, document.id, token, attempts=1, error_code=None)
            await session.execute(
                update(DocumentChunk),
                [
                    {"id": chunk.id, "embedding": vector}
                    for chunk, vector in zip(chunks, vectors, strict=True)
                ],
            )
        document.attempts = 1
        return True

    async def _hold(
        self, session: AsyncSession, document_id: uuid.UUID, token: uuid.UUID, **values: Any
    ) -> None:
        """Update the document and extend the lease, but only if this worker still holds it."""
        lease = func.clock_timestamp() + timedelta(seconds=self._settings.worker_lease_seconds)
        result = cast(
            CursorResult[Any],
            await session.execute(
                update(Document)
                .where(Document.id == document_id, Document.lease_token == token)
                .values({"lease_expires_at": lease, **values})
            ),
        )
        if result.rowcount == 0:
            raise _LeaseLost

    async def _retry_or_fail(
        self, document: Document, token: uuid.UUID, code: str, message: str, error: Exception
    ) -> None:
        limited = isinstance(error, ProviderRateLimited)
        limit = _MAX_RATE_LIMITED_ATTEMPTS if limited else _MAX_ATTEMPTS
        permanent = isinstance(error, ProviderError) and not error.retryable
        if permanent or document.attempts >= limit:
            logger.warning(
                "document_failed", extra={"document_id": str(document.id), "error_code": code}
            )
            await self._fail(document.id, token, code, message)
            return
        delay = min(_FIRST_DELAY * 2 ** (document.attempts - 1), _MAX_DELAY)
        if limited:
            message = "Waiting for the AI service's usage limit to reset. This continues by itself."
        logger.info(
            "document_retry",
            extra={"document_id": str(document.id), "error_code": code, "retry_in": delay},
        )
        await self._release(
            document.id,
            token,
            status=DocumentStatus.QUEUED,
            error_code=code,
            error_message=message,
            next_attempt_at=func.clock_timestamp() + timedelta(seconds=delay),
        )

    async def _fail(
        self, document_id: uuid.UUID, token: uuid.UUID, code: str, message: str
    ) -> None:
        await self._release(
            document_id,
            token,
            status=DocumentStatus.FAILED,
            error_code=code,
            error_message=message,
        )

    async def _release(self, document_id: uuid.UUID, token: uuid.UUID, **values: Any) -> None:
        try:
            async with self._sessions() as session, session.begin():
                await self._hold(
                    session, document_id, token, lease_token=None, lease_expires_at=None, **values
                )
                if values.get("status") == DocumentStatus.FAILED:
                    await session.execute(
                        delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
                    )
        except _LeaseLost:
            pass


async def queue_reindex(session: AsyncSession, embedding_model: str) -> int:
    """Queue every document whose vectors came from a different embedding model."""
    result = cast(
        CursorResult[Any],
        await session.execute(
            update(Document)
            .where(
                Document.status == DocumentStatus.READY,
                Document.embedding_model != embedding_model,
            )
            .values(
                status=DocumentStatus.QUEUED,
                attempts=0,
                next_attempt_at=func.clock_timestamp(),
            )
        ),
    )
    return result.rowcount
