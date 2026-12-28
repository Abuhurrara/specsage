"""Put every question through the real pipeline, in a database of its own.

Progress is saved after each question. When a free tier's limit stops a run, the next run
continues where it ended, as long as the documents, code and models are still the same.
"""

import asyncio
import hashlib
import json
import logging
import os
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import psycopg
from alembic.config import Config
from pydantic import BaseModel
from sqlalchemy import make_url, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from alembic import command
from app.core.config import Settings, get_settings
from app.core.db import get_engine, get_sessionmaker
from app.core.errors import AppError
from app.models import Document, DocumentStatus, Workspace
from app.providers.base import Embedder, Generator, ProviderError
from app.providers.factory import get_embedder, get_generator
from app.rag.retrieval import Passage
from app.services.access import Principal
from app.services.answering import Answering, Done
from app.services.documents import create_document
from app.services.ingestion import Ingestion
from evals.scoring import DOCUMENTS, FOLDER, Outcome, Question

BACKEND = FOLDER.parent
_INGESTION_SECONDS = 15 * 60
_MAX_FAILURES_IN_A_ROW = 3


class Stopped(Exception):
    """The run cannot continue now. The message says what to do."""


class Run(BaseModel):
    """Everything that a report needs. Saved as JSON."""

    fingerprint: str
    settings: dict[str, Any]
    outcomes: dict[str, Outcome] = {}


def use_eval_database() -> Settings:
    """Point the application at its own database, next to the configured one."""
    url = make_url(get_settings().database_url)
    if not (url.database or "").endswith("_eval"):
        url = url.set(database=f"{url.database}_eval")
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
    get_settings.cache_clear()
    admin = url.set(drivername="postgresql", database="postgres")
    with psycopg.connect(admin.render_as_string(hide_password=False), autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [url.database])
        if not exists.fetchone():
            conn.execute(
                psycopg.sql.SQL("CREATE DATABASE {}").format(
                    psycopg.sql.Identifier(url.database or "")
                )
            )
    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
    logging.getLogger().setLevel(logging.ERROR)
    return get_settings()


def describe(settings: Settings, embedder: Embedder) -> dict[str, Any]:
    """The settings that change results, without secrets."""
    name = settings.ai_provider
    return {
        "provider": name,
        "answer_model": getattr(settings, f"{name}_model", name),
        "utility_model": getattr(settings, f"{name}_utility_model", name),
        "embedding_model": embedder.model_id,
        **{
            key: getattr(settings, key)
            for key in (
                "chunk_max_chars",
                "chunk_overlap_chars",
                "retrieval_candidates",
                "max_passages",
                "min_similarity",
                "reranker",
                "rerank_min_score",
                "history_messages",
            )
        },
    }


def fingerprint(described: dict[str, Any]) -> str:
    """Changes whenever the documents, the pipeline or its settings change."""
    digest = hashlib.sha256(json.dumps(described, sort_keys=True).encode())
    files = [*DOCUMENTS.glob("*.pdf"), *(BACKEND / "app/rag").glob("*.py")]
    files += [BACKEND / "app/services/answering.py", *(BACKEND / "app/providers").glob("*.py")]
    for file in sorted(files):
        digest.update(file.name.encode() + hashlib.sha256(file.read_bytes()).digest())
    return digest.hexdigest()[:16]


class _WatchedGenerator:
    """Notices failed helper calls. The product carries on without them, a measurement must not."""

    def __init__(self, generator: Generator) -> None:
        self._generator = generator
        self.error: ProviderError | None = None

    def stream_text(self, *, instructions: str, prompt: str) -> AsyncIterator[str]:
        return self._generator.stream_text(instructions=instructions, prompt=prompt)

    async def generate_json(
        self, *, instructions: str, prompt: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        try:
            return await self._generator.generate_json(
                instructions=instructions, prompt=prompt, schema=schema
            )
        except ProviderError as exc:
            self.error = exc
            raise


class _RecordingAnswering(Answering):
    """The real pipeline, which also remembers what was found on the way."""

    candidates: list[Passage]
    passages: list[Passage]

    async def _retrieve(self, workspace_id: uuid.UUID, question: str) -> list[Passage]:
        self.candidates = await super()._retrieve(workspace_id, question)
        return self.candidates

    async def _select(self, question: str, candidates: list[Passage]) -> list[Passage]:
        self.passages = await super()._select(question, candidates)
        return self.passages


async def ask(
    question: Question,
    workspace_id: uuid.UUID,
    sessions: async_sessionmaker[AsyncSession],
    embedder: Embedder,
    generator: Generator,
    settings: Settings,
) -> Outcome:
    watched = _WatchedGenerator(generator)
    answering = _RecordingAnswering(sessions, embedder, watched, settings)
    prepared = await answering.prepare(Principal(workspace_id), question.question, None)
    history = [(turn.role, turn.text) for turn in question.history]
    message = None
    async for event in answering.answer(replace(prepared, history=list(history))):
        if isinstance(event, Done):
            message = event.message
    if watched.error:
        raise AppError(watched.error.code, watched.error.message)
    if message is None or message.status not in ("answered", "not_found"):
        raise RuntimeError("the answer ended without a result")
    return Outcome(
        status=message.status,
        answer=message.content,
        cited=[(c.document_name, c.page) for c in message.citations],
        candidates=[(p.document_name, p.page) for p in answering.candidates],
        passages=[(p.document_name, p.page) for p in answering.passages],
        best_similarity=round(max((p.similarity for p in answering.candidates), default=0), 3),
    )


async def add_documents(
    name: str, sessions: async_sessionmaker[AsyncSession], embedder: Embedder, settings: Settings
) -> uuid.UUID:
    """Upload and process the sample documents once for each fingerprint."""
    async with sessions() as session:
        workspace = await session.scalar(select(Workspace).where(Workspace.name == name))
        if workspace is None:
            workspace = Workspace(name=name)
            session.add(workspace)
            await session.commit()
        known = set(
            await session.scalars(
                select(Document.name).where(Document.workspace_id == workspace.id)
            )
        )
        for file in sorted(DOCUMENTS.glob("*.pdf")):
            if file.name not in known:
                await create_document(
                    session, Principal(workspace.id), settings, file.name, file.read_bytes()
                )
        workspace_id = workspace.id

    ingestion = Ingestion(sessions, embedder, settings)
    deadline = time.monotonic() + _INGESTION_SECONDS
    while True:
        while await ingestion.process_next():
            pass
        async with sessions() as session:
            rows = await session.scalars(
                select(Document).where(Document.workspace_id == workspace_id)
            )
            documents = rows.all()
        for document in documents:
            if document.status == DocumentStatus.FAILED:
                raise Stopped(f"{document.name} failed: {document.error_message}")
        if all(document.status == DocumentStatus.READY for document in documents):
            return workspace_id
        if time.monotonic() > deadline:
            raise Stopped("The documents are not ready yet, probably because of a usage limit.")
        await asyncio.sleep(5)


async def run(questions: list[Question], folder: Path) -> Run:
    """Answer every question that has no saved result yet."""
    settings = get_settings().model_copy(
        # The product's own limits are not what is being measured.
        update={"daily_questions": 10**6, "daily_questions_total": 10**6}
    )
    try:
        embedder, generator = get_embedder(), get_generator()
    except ProviderError as exc:
        raise Stopped(f"{exc}. Add your key to the .env file first.") from None
    described = describe(settings, embedder)
    result = Run(fingerprint=fingerprint(described), settings=described)
    file = folder / f"{result.fingerprint}.json"
    if file.exists():
        result = Run.model_validate_json(file.read_text(encoding="utf-8"))
    sessions = get_sessionmaker()
    try:
        print("Preparing the documents ...", flush=True)
        workspace_id = await add_documents(result.fingerprint, sessions, embedder, settings)
        failures = 0
        for position, question in enumerate(questions, start=1):
            key = _key(question)
            if key in result.outcomes:
                continue
            label = f"{position}/{len(questions)} {question.id}"
            try:
                outcome = await ask(question, workspace_id, sessions, embedder, generator, settings)
            except AppError as exc:
                failures += 1
                print(f"{label}: {exc.code}", flush=True)
                if exc.code in ("ai_rate_limited", "ai_not_configured"):
                    raise Stopped(exc.message) from None
                if failures == _MAX_FAILURES_IN_A_ROW:
                    raise Stopped("The AI service keeps failing.") from None
                continue
            failures = 0
            result.outcomes[key] = outcome
            file.write_text(result.model_dump_json(indent=1), encoding="utf-8")
            print(f"{label}: {outcome.status}", flush=True)
    finally:
        await get_engine().dispose()
    return result


def outcomes_for(questions: list[Question], result: Run) -> dict[str, Outcome]:
    """Outcomes by question id, without those of questions that have changed since."""
    found = {q.id: result.outcomes.get(_key(q)) for q in questions}
    return {name: outcome for name, outcome in found.items() if outcome}


def _key(question: Question) -> str:
    text = json.dumps([question.question, [t.model_dump() for t in question.history]])
    return f"{question.id}-{hashlib.sha256(text.encode()).hexdigest()[:8]}"
