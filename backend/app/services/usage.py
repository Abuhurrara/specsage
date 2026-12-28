"""Usage numbers for the dashboard, computed from the stored chats."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Date, Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.models import AnswerStatus, Document, DocumentStatus, Feedback, Message
from app.services.access import Principal

_MAX_UNANSWERED = 20


@dataclass(frozen=True)
class UsageDay:
    day: date
    answered: int = 0
    not_found: int = 0
    failed: int = 0


@dataclass(frozen=True)
class Usage:
    days: list[UsageDay]
    questions: int
    answered: int
    not_found: int
    failed: int  # an error, or the person stopped waiting
    median_response_ms: int | None
    helpful: int
    unhelpful: int
    documents: int
    documents_ready: int
    unanswered: Sequence[Row[Any, Any]] | None  # question, asked_at


async def get_usage(session: AsyncSession, member: Principal, days: int) -> Usage:
    today = datetime.now(UTC).date()
    first = today - timedelta(days=days - 1)

    # Pair each question with the message that follows it, which is its answer if there is one.
    def following(column: InstrumentedAttribute[Any]) -> ColumnElement[Any]:
        return func.lead(column).over(
            partition_by=Message.conversation_id, order_by=Message.sequence
        )

    messages = (
        select(
            Message.role,
            Message.content,
            Message.created_at,
            following(Message.status).label("outcome"),
            following(Message.duration_ms).label("duration_ms"),
            following(Message.feedback).label("feedback"),
        )
        .where(
            Message.workspace_id == member.workspace_id,
            Message.created_at >= datetime(first.year, first.month, first.day, tzinfo=UTC),
        )
        .subquery()
    )
    asked = select(messages).where(messages.c.role == "user").subquery()
    answered = asked.c.outcome == AnswerStatus.ANSWERED
    not_found = asked.c.outcome == AnswerStatus.NOT_FOUND

    day = func.timezone("UTC", asked.c.created_at).cast(Date).label("day")
    rows = await session.execute(
        select(
            day,
            func.count().filter(answered),
            func.count().filter(not_found),
            func.count(),
        ).group_by(day)
    )
    by_day = {
        row_day: UsageDay(row_day, good, missing, total - good - missing)
        for row_day, good, missing, total in rows
    }
    series = [
        by_day.get(date_, UsageDay(date_))
        for date_ in (first + timedelta(days=n) for n in range(days))
    ]

    median, helpful, unhelpful = (
        await session.execute(
            select(
                func.percentile_cont(0.5)
                .within_group(asked.c.duration_ms)
                .filter(answered | not_found),
                func.count().filter(asked.c.feedback == Feedback.HELPFUL),
                func.count().filter(asked.c.feedback == Feedback.UNHELPFUL),
            )
        )
    ).one()
    documents, ready = (
        await session.execute(
            select(
                func.count(), func.count().filter(Document.status == DocumentStatus.READY)
            ).where(Document.workspace_id == member.workspace_id)
        )
    ).one()

    unanswered = None
    if member.is_owner:
        unanswered = (
            await session.execute(
                select(asked.c.content.label("question"), asked.c.created_at.label("asked_at"))
                .where(not_found)
                .order_by(asked.c.created_at.desc())
                .limit(_MAX_UNANSWERED)
            )
        ).all()

    totals = {
        name: sum(getattr(item, name) for item in series)
        for name in ("answered", "not_found", "failed")
    }
    return Usage(
        days=series,
        questions=sum(totals.values()),
        **totals,
        median_response_ms=None if median is None else round(median),
        helpful=helpful,
        unhelpful=unhelpful,
        documents=documents,
        documents_ready=ready,
        unanswered=unanswered,
    )
