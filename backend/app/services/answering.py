"""Answer a question from the documents of one workspace."""

import logging
import time
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from http import HTTPStatus

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.models import (
    AnswerStatus,
    Conversation,
    Document,
    DocumentChunk,
    DocumentStatus,
    Message,
    MessageCitation,
)
from app.providers.base import (
    Embedder,
    Generator,
    ProviderError,
    ProviderRejected,
    ProviderTimeout,
)
from app.rag.citations import CitedAnswer
from app.rag.prompts import (
    ANSWER_INSTRUCTIONS,
    REWRITE_INSTRUCTIONS,
    REWRITE_SCHEMA,
    passages_prompt,
    rewrite_prompt,
)
from app.rag.rerank import is_plausible, select_passages
from app.rag.retrieval import Passage, retrieve
from app.rag.text import is_arabic
from app.services.access import Principal
from app.services.limits import use_daily_allowance

logger = logging.getLogger(__name__)

_NOT_FOUND_TEXT = {
    True: "لم أجد إجابة عن هذا السؤال في مستنداتك.",
    False: "I could not find an answer to this question in your documents.",
}


@dataclass(frozen=True)
class Progress:
    stage: str  # searching, reading or answering


@dataclass(frozen=True)
class Delta:
    text: str


@dataclass(frozen=True)
class Done:
    message: Message


Event = Progress | Delta | Done


@dataclass(frozen=True)
class PreparedQuestion:
    """A question that passed every check that can fail before an answer starts."""

    workspace_id: uuid.UUID
    conversation_id: uuid.UUID
    question: str
    history: list[tuple[str, str]]


def provider_app_error(exc: ProviderError) -> AppError:
    status = HTTPStatus.SERVICE_UNAVAILABLE
    if isinstance(exc, ProviderTimeout):
        status = HTTPStatus.GATEWAY_TIMEOUT
    elif isinstance(exc, ProviderRejected):
        status = HTTPStatus.BAD_GATEWAY
    retry_after = round(exc.retry_after) or 1 if exc.retry_after is not None else None
    return AppError(exc.code, exc.message, status, retry_after)


class Answering:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        embedder: Embedder,
        generator: Generator,
        settings: Settings,
    ) -> None:
        self._sessions = sessions
        self._embedder = embedder
        self._generator = generator
        self._settings = settings

    async def prepare(
        self, caller: Principal, question: str, conversation_id: uuid.UUID | None
    ) -> PreparedQuestion:
        workspace_id = caller.workspace_id
        async with self._sessions() as session, session.begin():
            history: list[tuple[str, str]] = []
            if conversation_id is not None:
                history = await self._history(session, caller, conversation_id)
            await self._check_documents(session, workspace_id)
            await self._use_allowance(session, workspace_id)
            if conversation_id is None:
                conversation = Conversation(
                    workspace_id=workspace_id,
                    user_id=caller.user_id,
                    api_key_id=caller.api_key_id,
                    title=question[:120],
                )
                session.add(conversation)
                await session.flush()
                conversation_id = conversation.id
            session.add(
                Message(
                    workspace_id=workspace_id,
                    conversation_id=conversation_id,
                    role="user",
                    content=question,
                )
            )
        return PreparedQuestion(workspace_id, conversation_id, question, history)

    async def search(self, caller: Principal, query: str, limit: int) -> list[Passage]:
        """Find passages without writing an answer. Counts as a question, as it uses the AI too."""
        async with self._sessions() as session, session.begin():
            await self._check_documents(session, caller.workspace_id)
            await self._use_allowance(session, caller.workspace_id)
        try:
            candidates = await self._retrieve(caller.workspace_id, query)
        except ProviderError as exc:
            raise provider_app_error(exc) from exc
        return [p for p in candidates if is_plausible(p, self._settings)][:limit]

    async def _retrieve(self, workspace_id: uuid.UUID, question: str) -> list[Passage]:
        vector = await self._embedder.embed_question(question)
        async with self._sessions() as session:
            return await retrieve(
                session,
                workspace_id=workspace_id,
                question=question,
                question_vector=vector,
                embedding_model=self._embedder.model_id,
                limit=self._settings.retrieval_candidates,
            )

    async def _select(self, question: str, candidates: list[Passage]) -> list[Passage]:
        return await select_passages(question, candidates, self._generator, self._settings)

    async def _use_allowance(self, session: AsyncSession, workspace_id: uuid.UUID) -> None:
        # The total protects the AI quota, which every workspace shares.
        await use_daily_allowance(
            session,
            f"daily-questions:{workspace_id}",
            self._settings.daily_questions,
            "Your workspace has reached its question limit for today.",
        )
        await use_daily_allowance(
            session,
            "daily-questions-total",
            self._settings.daily_questions_total,
            "SpecSage has reached its question limit for today.",
        )

    async def _history(
        self, session: AsyncSession, caller: Principal, conversation_id: uuid.UUID
    ) -> list[tuple[str, str]]:
        exists = await session.scalar(
            select(Conversation.id).where(
                Conversation.id == conversation_id, caller.owns_conversation()
            )
        )
        if exists is None:
            raise AppError(
                "conversation_not_found", "The conversation does not exist.", HTTPStatus.NOT_FOUND
            )
        rows = await session.execute(
            select(Message.role, Message.content)
            .where(
                Message.conversation_id == conversation_id,
                Message.workspace_id == caller.workspace_id,
                Message.status.is_distinct_from(AnswerStatus.ERROR),
            )
            .order_by(Message.sequence.desc())
            .limit(self._settings.history_messages)
        )
        return [(role, content) for role, content in reversed(rows.all())]

    async def _check_documents(self, session: AsyncSession, workspace_id: uuid.UUID) -> None:
        rows = await session.execute(
            select(Document.status, Document.embedding_model, func.count())
            .where(Document.workspace_id == workspace_id)
            .group_by(Document.status, Document.embedding_model)
        )
        groups = [(status, model) for status, model, _ in rows]
        ready = {model for status, model in groups if status == DocumentStatus.READY}
        if ready - {self._embedder.model_id}:
            raise AppError(
                "reindex_required",
                "The embedding model has changed. An administrator must re-index the documents.",
                HTTPStatus.CONFLICT,
            )
        if ready:
            return
        waiting = {DocumentStatus.QUEUED, DocumentStatus.PROCESSING}
        if any(status in waiting for status, _ in groups):
            raise AppError(
                "documents_not_ready",
                "Your documents are still being processed. Please try again shortly.",
                HTTPStatus.CONFLICT,
            )
        raise AppError(
            "no_documents", "Upload a document before asking a question.", HTTPStatus.CONFLICT
        )

    async def answer(self, prepared: PreparedQuestion) -> AsyncIterator[Event]:
        """Yield progress and text, then exactly one Done. Failures are raised as AppError."""
        started = time.perf_counter()
        try:
            try:
                async for event in self._answer(prepared, started):
                    yield event
            except ProviderError as exc:
                await self._save(prepared, "", AnswerStatus.ERROR, [], started)
                raise provider_app_error(exc) from exc
        except AppError:
            raise
        except Exception as exc:
            logger.exception("answer_error")
            raise AppError(
                "internal_error",
                "Something went wrong on our side.",
                HTTPStatus.INTERNAL_SERVER_ERROR,
            ) from exc

    async def _answer(self, prepared: PreparedQuestion, started: float) -> AsyncIterator[Event]:
        yield Progress("searching")
        question = await self._standalone_question(prepared)
        candidates = await self._retrieve(prepared.workspace_id, question)

        yield Progress("reading")
        passages = await self._select(question, candidates)
        logger.info(
            "retrieval",
            extra={
                "candidates": len(candidates),
                "passages": len(passages),
                "best_similarity": round(max((c.similarity for c in candidates), default=0), 3),
            },
        )
        answer = CitedAnswer(len(passages))
        if passages:
            yield Progress("answering")
            pieces = self._generator.stream_text(
                instructions=ANSWER_INSTRUCTIONS, prompt=passages_prompt(question, passages)
            )
            received = False
            async for piece in pieces:
                received = received or bool(piece.strip())
                if text := answer.feed(piece):
                    yield Delta(text)
            if text := answer.finish():
                yield Delta(text)
            if not received:
                raise ProviderError("empty answer")

        if answer.is_supported and not answer.is_refusal:
            message = await self._save(
                prepared,
                answer.text,
                AnswerStatus.ANSWERED,
                [(number, passages[number - 1]) for number in sorted(answer.cited)],
                started,
            )
        else:
            if passages and not answer.is_refusal:
                logger.warning("answer_without_citations")
            text = _NOT_FOUND_TEXT[is_arabic(prepared.question)]
            message = await self._save(prepared, text, AnswerStatus.NOT_FOUND, [], started)
            yield Delta(text)
        yield Done(message)

    async def _standalone_question(self, prepared: PreparedQuestion) -> str:
        """Resolve references such as "and how do I request it?" before searching."""
        if not prepared.history:
            return prepared.question
        try:
            result = await self._generator.generate_json(
                instructions=REWRITE_INSTRUCTIONS,
                prompt=rewrite_prompt(prepared.history, prepared.question),
                schema=REWRITE_SCHEMA,
            )
            rewritten = str(result.get("question", "")).strip()
        except ProviderError as exc:
            logger.warning("rewrite_skipped", extra={"error_code": exc.code})
            rewritten = ""
        if rewritten:
            return rewritten[: self._settings.max_question_chars]
        earlier = [content for role, content in prepared.history if role == "user"]
        return " ".join([*earlier[-1:], prepared.question])

    async def _save(
        self,
        prepared: PreparedQuestion,
        content: str,
        status: AnswerStatus,
        citations: Sequence[tuple[int, Passage]],
        started: float,
    ) -> Message:
        async with self._sessions() as session, session.begin():
            # A cited document may have been deleted while the answer was being written.
            # The lock keeps the remaining ones in place until the citations are saved.
            existing = set(
                await session.scalars(
                    select(DocumentChunk.id)
                    .where(DocumentChunk.id.in_([passage.chunk_id for _, passage in citations]))
                    .with_for_update(key_share=True)
                )
            )
            message = Message(
                workspace_id=prepared.workspace_id,
                conversation_id=prepared.conversation_id,
                role="assistant",
                content=content,
                status=status,
                duration_ms=round((time.perf_counter() - started) * 1000),
                citations=[
                    MessageCitation(
                        number=number,
                        chunk_id=passage.chunk_id if passage.chunk_id in existing else None,
                        document_id=passage.document_id if passage.chunk_id in existing else None,
                        document_name=passage.document_name,
                        page=passage.page,
                        section=passage.section,
                    )
                    for number, passage in citations
                ],
            )
            session.add(message)
        return message
