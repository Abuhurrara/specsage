import uuid
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin


class AnswerStatus(StrEnum):
    ANSWERED = "answered"
    NOT_FOUND = "not_found"
    ERROR = "error"


class Feedback(StrEnum):
    HELPFUL = "helpful"
    UNHELPFUL = "unhelpful"


class Conversation(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (UniqueConstraint("id", "workspace_id"),)

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    # Chats are private to the person, or the API key, that started them.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    api_key_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("api_keys.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(120))


class Message(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["conversation_id", "workspace_id"],
            ["conversations.id", "conversations.workspace_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("role IN ('user', 'assistant')", name="role"),
        CheckConstraint("status IN ('answered', 'not_found', 'error')", name="status"),
        CheckConstraint("feedback IN ('helpful', 'unhelpful')", name="feedback"),
        Index("ix_messages_conversation_id_sequence", "conversation_id", "sequence"),
        Index("ix_messages_workspace_id_created_at", "workspace_id", "created_at"),
    )

    conversation_id: Mapped[uuid.UUID]
    workspace_id: Mapped[uuid.UUID]
    sequence: Mapped[int] = mapped_column(Identity(always=True))
    role: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text)
    # Set on assistant messages only.
    status: Mapped[str | None] = mapped_column(String(20))
    duration_ms: Mapped[int | None]
    feedback: Mapped[str | None] = mapped_column(String(10))

    citations: Mapped[list["MessageCitation"]] = relationship(
        order_by="MessageCitation.number", lazy="raise"
    )


class MessageCitation(Base):
    """A validated link from an answer to a passage that was retrieved for it."""

    __tablename__ = "message_citations"

    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    number: Mapped[int] = mapped_column(primary_key=True)
    # Null once the source document is deleted or re-chunked.
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="SET NULL"), index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), index=True
    )
    document_name: Mapped[str] = mapped_column(String(255))
    page: Mapped[int | None]
    section: Mapped[str | None] = mapped_column(Text)
