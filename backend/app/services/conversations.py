"""Chat history. Every query is limited to one workspace."""

import uuid
from collections.abc import Sequence
from http import HTTPStatus

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import AppError
from app.models import Conversation, Message


async def list_conversations(
    session: AsyncSession, workspace_id: uuid.UUID, limit: int, offset: int
) -> Sequence[Conversation]:
    rows = await session.scalars(
        select(Conversation)
        .where(Conversation.workspace_id == workspace_id)
        .order_by(Conversation.created_at.desc(), Conversation.id)
        .limit(limit)
        .offset(offset)
    )
    return rows.all()


async def get_conversation(
    session: AsyncSession, workspace_id: uuid.UUID, conversation_id: uuid.UUID
) -> Conversation:
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.workspace_id == workspace_id
        )
    )
    if conversation is None:
        raise AppError(
            "conversation_not_found", "The conversation does not exist.", HTTPStatus.NOT_FOUND
        )
    return conversation


async def get_messages(
    session: AsyncSession, workspace_id: uuid.UUID, conversation_id: uuid.UUID
) -> Sequence[Message]:
    rows = await session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.workspace_id == workspace_id)
        .options(selectinload(Message.citations))
        .order_by(Message.sequence)
    )
    return rows.all()


async def delete_conversation(
    session: AsyncSession, workspace_id: uuid.UUID, conversation_id: uuid.UUID
) -> None:
    await session.delete(await get_conversation(session, workspace_id, conversation_id))
    await session.commit()
