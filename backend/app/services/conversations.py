"""Chat history. Every query is limited to one workspace and to the caller's own chats."""

import uuid
from collections.abc import Sequence
from http import HTTPStatus

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import AppError
from app.models import AnswerStatus, Conversation, Feedback, Message
from app.services.access import Principal


async def list_conversations(
    session: AsyncSession, caller: Principal, limit: int, offset: int
) -> Sequence[Conversation]:
    rows = await session.scalars(
        select(Conversation)
        .where(caller.owns_conversation())
        .order_by(Conversation.created_at.desc(), Conversation.id)
        .limit(limit)
        .offset(offset)
    )
    return rows.all()


async def get_conversation(
    session: AsyncSession, caller: Principal, conversation_id: uuid.UUID
) -> Conversation:
    conversation = await session.scalar(
        select(Conversation).where(Conversation.id == conversation_id, caller.owns_conversation())
    )
    if conversation is None:
        raise AppError(
            "conversation_not_found", "The conversation does not exist.", HTTPStatus.NOT_FOUND
        )
    return conversation


async def get_messages(
    session: AsyncSession, caller: Principal, conversation_id: uuid.UUID
) -> Sequence[Message]:
    await get_conversation(session, caller, conversation_id)
    rows = await session.scalars(
        select(Message)
        .where(
            Message.conversation_id == conversation_id, Message.workspace_id == caller.workspace_id
        )
        .options(selectinload(Message.citations))
        .order_by(Message.sequence)
    )
    return rows.all()


async def delete_conversation(
    session: AsyncSession, caller: Principal, conversation_id: uuid.UUID
) -> None:
    await session.delete(await get_conversation(session, caller, conversation_id))
    await session.commit()


async def set_feedback(
    session: AsyncSession, caller: Principal, message_id: uuid.UUID, feedback: Feedback | None
) -> None:
    """Rate an answer in one of the caller's own chats."""
    own_chats = select(Conversation.id).where(caller.owns_conversation())
    found = await session.scalar(
        update(Message)
        .where(
            Message.id == message_id,
            Message.workspace_id == caller.workspace_id,
            Message.conversation_id.in_(own_chats),
            Message.status.in_([AnswerStatus.ANSWERED, AnswerStatus.NOT_FOUND]),
        )
        .values(feedback=feedback)
        .returning(Message.id)
    )
    if found is None:
        raise AppError("message_not_found", "The message does not exist.", HTTPStatus.NOT_FOUND)
    await session.commit()
