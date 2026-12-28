import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.core.config import get_settings
from app.models import Feedback
from app.rag.text import clean_text
from app.schemas.documents import PassageOut


def _check_question(value: str) -> str:
    value = clean_text(value).strip()  # also drops characters the database cannot store
    if not value:
        raise ValueError("The question is empty")
    limit = get_settings().max_question_chars
    if len(value) > limit:
        raise ValueError(f"The question is longer than {limit} characters")
    return value


Question = Annotated[str, StringConstraints(strict=True), AfterValidator(_check_question)]


class AskRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"question": "How many days of annual leave do I get?"}]}
    )

    question: Question
    # Send the conversation_id of an earlier answer to ask a follow-up question.
    conversation_id: uuid.UUID | None = None


class SearchRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"query": "annual leave"}]})

    query: Question
    limit: int = Field(default=5, ge=1, le=10)


class SearchOut(BaseModel):
    results: list[PassageOut]  # best first


class CitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    number: int
    # Null when the source document has been deleted.
    chunk_id: uuid.UUID | None
    document_id: uuid.UUID | None
    document_name: str
    page: int | None
    section: str | None


class AnswerOut(BaseModel):
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    status: Literal["answered", "not_found"]
    answer: str
    citations: list[CitationOut]
    duration_ms: int


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    status: Literal["answered", "not_found", "error"] | None
    citations: list[CitationOut]
    feedback: Feedback | None
    created_at: datetime


class FeedbackUpdate(BaseModel):
    feedback: Feedback | None  # null removes it


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]
