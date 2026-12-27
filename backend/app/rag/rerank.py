"""Decide which retrieved passages are good enough to answer from."""

import logging

from app.core.config import Settings
from app.providers.base import Generator, ProviderError
from app.rag.prompts import RERANK_INSTRUCTIONS, RERANK_SCHEMA, passages_prompt
from app.rag.retrieval import Passage

logger = logging.getLogger(__name__)


def is_plausible(passage: Passage, settings: Settings) -> bool:
    """A vector search always finds a nearest passage, however unrelated it is."""
    return passage.keyword_match or passage.similarity >= settings.min_similarity


async def select_passages(
    question: str, candidates: list[Passage], generator: Generator, settings: Settings
) -> list[Passage]:
    """Return the passages worth answering from, best first. Empty means weak evidence."""
    if not any(is_plausible(p, settings) for p in candidates):
        return []
    if settings.reranker == "llm":
        try:
            scores = await _score(question, candidates, generator)
        except ProviderError as exc:
            # Reranking improves results but is not essential, so fall back to similarity.
            logger.warning("rerank_skipped", extra={"error_code": exc.code})
        else:
            relevant = [
                (scores[number], passage)
                for number, passage in enumerate(candidates, start=1)
                if scores.get(number, 0) >= settings.rerank_min_score
            ]
            # sorted() is stable, so equal scores keep their retrieval order.
            relevant.sort(key=lambda item: item[0], reverse=True)
            return [passage for _, passage in relevant[: settings.max_passages]]
    similar = [p for p in candidates if p.similarity >= settings.min_similarity]
    return similar[: settings.max_passages]


async def _score(question: str, candidates: list[Passage], generator: Generator) -> dict[int, int]:
    result = await generator.generate_json(
        instructions=RERANK_INSTRUCTIONS,
        prompt=passages_prompt(question, candidates),
        schema=RERANK_SCHEMA,
    )
    try:
        scores = {int(item["id"]): int(item["score"]) for item in result["scores"]}
    except (KeyError, TypeError, ValueError) as exc:
        raise ProviderError("malformed rerank scores") from exc
    if not scores.keys() & set(range(1, len(candidates) + 1)):
        raise ProviderError("rerank scores match no passage")
    return scores
