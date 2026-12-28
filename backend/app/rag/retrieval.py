"""Hybrid search: vectors for meaning, full-text for exact words, merged by rank."""

import uuid
from dataclasses import dataclass

from sqlalchemy import Select, func, literal, select, text
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.models import Document, DocumentChunk, DocumentStatus
from app.rag.text import split_by_script

# The usual constant for reciprocal rank fusion. A larger value flattens the difference
# between top ranks, so agreement between the two searches counts for more.
_RRF_K = 60


@dataclass(frozen=True)
class Passage:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    page: int | None
    section: str | None
    content: str
    similarity: float  # cosine similarity to the question
    keyword_match: bool


def search_vector(content: str, section: str | None = None) -> ColumnElement[str]:
    """SQL expression that indexes a passage. English and Arabic use their own stemmers."""
    latin, arabic = split_by_script(f"{section or ''}\n{content}")
    return func.to_tsvector(text("'english'"), latin).op("||")(
        func.to_tsvector(text("'arabic'"), arabic)
    )


def fuse(*rankings: list[uuid.UUID]) -> list[uuid.UUID]:
    """Reciprocal rank fusion: score each item by its position in every list it appears in."""
    scores: dict[uuid.UUID, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1 / (_RRF_K + rank)
    return sorted(scores, key=lambda item: scores[item], reverse=True)


async def retrieve(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    question: str,
    question_vector: list[float],
    embedding_model: str,
    limit: int,
) -> list[Passage]:
    distance = DocumentChunk.embedding.cosine_distance(question_vector)

    def searchable(statement: Select) -> Select:
        return statement.join(Document, Document.id == DocumentChunk.document_id).where(
            DocumentChunk.workspace_id == workspace_id,
            Document.workspace_id == workspace_id,
            Document.status == DocumentStatus.READY,
            Document.embedding_model == embedding_model,
        )

    # Keep scanning the index until enough rows of this workspace are found.
    await session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    by_vector = await session.scalars(
        searchable(select(DocumentChunk.id)).order_by(distance).limit(limit)
    )
    vector_ids = list(by_vector)

    # Match any word of the question. Requiring all of them would fail on natural questions.
    words = func.unnest(search_vector(question)).table_valued("lexeme", "positions", "weights")
    query = (
        select(func.string_agg(func.quote_literal(words.c.lexeme), literal(" | ")).cast(TSQUERY))
        .select_from(words)
        .scalar_subquery()
    )
    by_keyword = await session.scalars(
        searchable(select(DocumentChunk.id))
        .where(DocumentChunk.search.op("@@")(query))
        .order_by(func.ts_rank_cd(DocumentChunk.search, query, 1).desc(), DocumentChunk.id)
        .limit(limit)
    )
    keyword_ids = list(by_keyword)

    ids = fuse(vector_ids, keyword_ids)[:limit]
    rows = await session.execute(
        searchable(select(DocumentChunk, Document.name, (1 - distance).label("similarity"))).where(
            DocumentChunk.id.in_(ids)
        )
    )
    found = {
        chunk.id: Passage(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            document_name=name,
            page=chunk.page,
            section=chunk.section,
            content=chunk.content,
            similarity=float(similarity),
            keyword_match=chunk.id in keyword_ids,
        )
        for chunk, name, similarity in rows
    }
    return [found[item] for item in ids if item in found]
