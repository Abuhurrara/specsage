from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class UsageDay(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    day: date
    answered: int
    not_found: int
    failed: int


class UnansweredQuestion(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    question: str
    asked_at: datetime


class UsageOut(BaseModel):
    """What happened in a workspace. Days are in UTC."""

    model_config = ConfigDict(from_attributes=True)

    days: list[UsageDay]
    questions: int
    answered: int
    not_found: int
    failed: int
    median_response_ms: int | None
    helpful: int
    unhelpful: int
    documents: int
    documents_ready: int
    # The latest questions without an answer. Null for members, who only see totals.
    unanswered: list[UnansweredQuestion] | None
