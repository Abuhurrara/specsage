import uuid
from collections.abc import AsyncIterator
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.api.deps import AnsweringDep, MemberDep, RateLimiterDep, ReaderDep, SessionDep, SettingsDep
from app.core.errors import AppError, error_body
from app.models import Message
from app.schemas.chat import (
    AnswerOut,
    AskRequest,
    CitationOut,
    ConversationDetail,
    ConversationOut,
    FeedbackUpdate,
    MessageOut,
)
from app.services import conversations
from app.services.answering import Delta, Done, PreparedQuestion, Progress
from app.services.limits import MINUTE

router = APIRouter(tags=["chat"])


async def prepare_question(
    body: AskRequest,
    caller: ReaderDep,  # listed first, so strangers learn nothing about the configuration
    limiter: RateLimiterDep,
    settings: SettingsDep,
    answering: AnsweringDep,
) -> PreparedQuestion:
    # A dependency, so that these errors get a normal HTTP status before streaming starts.
    await limiter.check((f"ask:{caller.actor}", settings.questions_per_minute, MINUTE))
    return await answering.prepare(caller, body.question, body.conversation_id)


PreparedDep = Annotated[PreparedQuestion, Depends(prepare_question)]


def _answer_out(message: Message) -> AnswerOut:
    return AnswerOut(
        conversation_id=message.conversation_id,
        message_id=message.id,
        status="answered" if message.status == "answered" else "not_found",
        answer=message.content,
        citations=[CitationOut.model_validate(c) for c in message.citations],
        duration_ms=message.duration_ms or 0,
    )


@router.post("/ask")
async def ask(prepared: PreparedDep, answering: AnsweringDep) -> AnswerOut:
    """Answer a question and return the whole result at once."""
    message: Message | None = None
    async for event in answering.answer(prepared):
        if isinstance(event, Done):
            message = event.message
    if message is None:
        raise RuntimeError("the answer ended without a result")
    return _answer_out(message)


@router.post("/ask/stream", response_class=EventSourceResponse)
async def ask_stream(
    prepared: PreparedDep, answering: AnsweringDep
) -> AsyncIterator[ServerSentEvent]:
    """Answer a question as server-sent events: `progress`, `delta`, then `done` or `error`.

    The `done` event carries the complete answer and its validated citations.
    """
    try:
        async for event in answering.answer(prepared):
            if isinstance(event, Progress):
                yield ServerSentEvent(
                    event="progress",
                    data={"stage": event.stage, "conversation_id": prepared.conversation_id},
                )
            elif isinstance(event, Delta):
                yield ServerSentEvent(event="delta", data={"text": event.text})
            else:
                yield ServerSentEvent(event="done", data=_answer_out(event.message))
    except AppError as exc:
        yield ServerSentEvent(event="error", data=error_body(exc.code, exc.message)["error"])


@router.get("/conversations")
async def list_conversations(
    session: SessionDep,
    caller: ReaderDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> list[ConversationOut]:
    rows = await conversations.list_conversations(session, caller, limit, offset)
    return [ConversationOut.model_validate(row) for row in rows]


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: uuid.UUID, session: SessionDep, caller: ReaderDep
) -> ConversationDetail:
    conversation = await conversations.get_conversation(session, caller, conversation_id)
    messages = await conversations.get_messages(session, caller, conversation_id)
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        messages=[MessageOut.model_validate(message) for message in messages],
    )


@router.delete("/conversations/{conversation_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID, session: SessionDep, caller: ReaderDep
) -> None:
    await conversations.delete_conversation(session, caller, conversation_id)


@router.put("/messages/{message_id}/feedback", status_code=HTTPStatus.NO_CONTENT)
async def set_feedback(
    message_id: uuid.UUID, body: FeedbackUpdate, session: SessionDep, member: MemberDep
) -> None:
    """Say whether an answer was helpful."""
    await conversations.set_feedback(session, member, message_id, body.feedback)
