import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update

from app.core.config import get_settings
from app.models import Document, DocumentChunk, Role, Workspace
from app.providers.base import ProviderError, ProviderRateLimited, ProviderRejected
from app.providers.fake import FakeProvider
from app.services.access import Principal
from app.services.documents import create_document, delete_document
from app.services.ingestion import queue_reindex
from tests.files import make_docx, make_pdf

LONG_TEXT = "\n\n".join(
    f"{n}. Rule {n}\n\nRule number {n} explains topic {n} in detail." for n in range(1, 8)
)


class FlakyEmbedder(FakeProvider):
    """Runs the queued effects in order: an exception to raise, or None to succeed."""

    def __init__(self, *effects, before=None):
        self.effects = list(effects)
        self.before = before
        self.batches: list[int] = []

    async def embed_passages(self, passages):
        if self.before:
            await self.before()
        effect = self.effects.pop(0) if self.effects else None
        if effect:
            raise effect
        self.batches.append(len(passages))
        return await super().embed_passages(passages)


async def add(sessions, data, name="policy.txt"):
    async with sessions() as session:
        workspace = Workspace(name="Main")
        session.add(workspace)
        await session.commit()
        return await create_document(session, Principal(workspace.id), get_settings(), name, data)


async def load(sessions, document_id):
    async with sessions() as session:
        return await session.get(Document, document_id)


async def make_due(sessions):
    async with sessions() as session:
        await session.execute(update(Document).values(next_attempt_at=func.clock_timestamp()))
        await session.commit()


async def count_chunks(sessions, *conditions):
    async with sessions() as session:
        return await session.scalar(
            select(func.count()).select_from(DocumentChunk).where(*conditions)
        )


async def test_pdf_becomes_ready_with_pages(add_document, sessions):
    data = make_pdf(["Annual leave is 25 days.", "Sick leave is 10 days."])
    document = await add_document(data, "leave.pdf")
    assert (document.status, document.page_count) == ("ready", 2)
    assert document.embedding_model == "fake:hashed-words"
    assert document.processed_at is not None
    async with sessions() as session:
        rows = await session.execute(
            select(DocumentChunk.page, DocumentChunk.content).order_by(DocumentChunk.position)
        )
        assert rows.all() == [(1, "Annual leave is 25 days."), (2, "Sick leave is 10 days.")]


async def test_docx_has_sections_instead_of_pages(add_document, sessions):
    data = make_docx([("Heading 1", "Leave"), ("Normal", "Annual leave is 25 days.")])
    document = await add_document(data, "leave.docx")
    assert (document.status, document.page_count) == ("ready", None)
    async with sessions() as session:
        chunk = await session.scalar(select(DocumentChunk))
    assert (chunk.page, chunk.section) == (None, "Leave")


async def test_scanned_pdf_fails_with_a_clear_message(add_document):
    document = await add_document(make_pdf(["", ""]), "scan.pdf")
    assert (document.status, document.error_code) == ("failed", "scanned_pdf")
    assert "OCR" in document.error_message


async def test_rate_limit_waits_and_resumes_where_it_stopped(sessions, make_ingestion):
    document = await add(sessions, LONG_TEXT.encode())
    embedder = FlakyEmbedder(None, ProviderRateLimited())
    ingestion = make_ingestion(embedder, embedding_batch_size=3)

    assert await ingestion.process_next()
    waiting = await load(sessions, document.id)
    assert (waiting.status, waiting.error_code) == ("queued", "ai_rate_limited")
    assert waiting.next_attempt_at > datetime.now(UTC)
    assert await count_chunks(sessions, DocumentChunk.embedding.is_not(None)) == 3
    assert not await ingestion.process_next(), "it must not retry before the delay is over"

    await make_due(sessions)
    assert await ingestion.process_next()
    ready = await load(sessions, document.id)
    assert (ready.status, ready.error_code, ready.error_message) == ("ready", None, None)
    assert embedder.batches == [3, 3, 1], "finished batches must not be embedded again"


async def test_gives_up_after_repeated_failures(sessions, make_ingestion):
    document = await add(sessions, b"Some text here.")
    ingestion = make_ingestion(FlakyEmbedder(*[ProviderError() for _ in range(9)]))
    for _ in range(5):
        assert (await load(sessions, document.id)).status == "queued"
        assert await ingestion.process_next()
        await make_due(sessions)
    failed = await load(sessions, document.id)
    assert (failed.status, failed.error_code) == ("failed", "ai_unavailable")
    assert await count_chunks(sessions) == 0


async def test_permanent_errors_fail_at_once(sessions, make_ingestion):
    document = await add(sessions, b"Some text here.")
    await make_ingestion(FlakyEmbedder(ProviderRejected())).process_next()
    assert (await load(sessions, document.id)).status == "failed"


async def test_unexpected_errors_do_not_leak_details(sessions, make_ingestion):
    document = await add(sessions, b"Some text here.")
    await make_ingestion(FlakyEmbedder(RuntimeError("secret detail"))).process_next()
    waiting = await load(sessions, document.id)
    assert (waiting.status, waiting.error_code) == ("queued", "processing_failed")
    assert "secret" not in waiting.error_message


async def test_document_deleted_during_processing(sessions, make_ingestion):
    document = await add(sessions, b"Some text here.")

    async def delete():
        async with sessions() as session:
            owner = Principal(document.workspace_id, user_id=uuid.uuid4(), role=Role.OWNER)
            await delete_document(session, owner, document.id)

    assert await make_ingestion(FlakyEmbedder(before=delete)).process_next()
    assert await load(sessions, document.id) is None
    assert await count_chunks(sessions) == 0


async def test_only_one_worker_can_hold_a_document(sessions, make_ingestion):
    document = await add(sessions, b"Some text here.")

    async def second_worker():
        assert not await make_ingestion().process_next()

    await make_ingestion(FlakyEmbedder(before=second_worker)).process_next()
    assert (await load(sessions, document.id)).status == "ready"


async def test_stale_worker_cannot_overwrite_its_successor(sessions, make_ingestion):
    document = await add(sessions, b"Some text here.")

    async def lease_expires_and_another_worker_finishes():
        async with sessions() as session:
            past = datetime.now(UTC) - timedelta(minutes=1)
            await session.execute(update(Document).values(lease_expires_at=past))
            await session.commit()
        assert await make_ingestion().process_next()

    stale = FlakyEmbedder(ProviderRejected(), before=lease_expires_and_another_worker_finishes)
    await make_ingestion(stale).process_next()
    assert (await load(sessions, document.id)).status == "ready"


async def test_file_that_keeps_killing_the_worker_is_given_up(sessions, make_ingestion):
    document = await add(sessions, b"Some text here.")
    async with sessions() as session:
        await session.execute(
            update(Document).values(
                status="processing",
                attempts=5,
                lease_token=uuid.uuid4(),
                lease_expires_at=datetime.now(UTC) - timedelta(minutes=1),
            )
        )
        await session.commit()
    await make_ingestion().process_next()
    assert (await load(sessions, document.id)).status == "failed"


async def test_reindex_after_changing_the_model(sessions, make_ingestion, add_document):
    document = await add_document("Some text here.")
    new_model = FlakyEmbedder()
    new_model.model_id = "fake:new-model"
    async with sessions() as session, session.begin():
        assert await queue_reindex(session, "fake:hashed-words") == 0
        assert await queue_reindex(session, new_model.model_id) == 1
    await make_ingestion(new_model).process_next()
    updated = await load(sessions, document.id)
    assert (updated.status, updated.embedding_model) == ("ready", "fake:new-model")
    assert new_model.batches == [1]
