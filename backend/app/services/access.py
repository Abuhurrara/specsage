"""Who is asking, and what they may see. Every workspace query starts from a Principal."""

import uuid
from dataclasses import dataclass

from sqlalchemy import ColumnElement

from app.models import Conversation, Role


@dataclass(frozen=True)
class Principal:
    """A verified caller: a member of the workspace, or one of its API keys."""

    workspace_id: uuid.UUID
    user_id: uuid.UUID | None = None
    api_key_id: uuid.UUID | None = None
    role: Role | None = None  # None for API keys

    @property
    def actor(self) -> str:
        return f"user:{self.user_id}" if self.user_id else f"key:{self.api_key_id}"

    @property
    def is_owner(self) -> bool:
        return self.role == Role.OWNER

    def owns_conversation(self) -> ColumnElement[bool]:
        """SQL condition for the conversations that this caller started in this workspace."""
        caller = (
            Conversation.user_id == self.user_id
            if self.user_id
            else Conversation.api_key_id == self.api_key_id
        )
        return (Conversation.workspace_id == self.workspace_id) & caller
