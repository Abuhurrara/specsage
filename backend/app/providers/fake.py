"""A deterministic offline provider for tests and local UI work. It has no intelligence.

Vectors are hashed word counts, so passages that share words with a question are "similar".
"""

import hashlib
import math
import re
from collections.abc import AsyncIterator
from typing import Any

from app.core.config import EMBEDDING_DIMENSIONS
from app.providers.base import PassageInput
from app.rag.text import split_by_script

_COMMON = frozenset(
    "a an and are as at be by can do does for from how i in is it of on or that the this to was "
    "what when which who will with you your".split()
)


def _words(text: str) -> set[str]:
    latin, arabic = split_by_script(text.lower())
    words = re.findall(r"[^\W_]+", latin) + [w.removeprefix("ال") for w in arabic.split()]
    return {w.rstrip("s") for w in words if w not in _COMMON}


class FakeProvider:
    model_id = "fake:hashed-words"

    async def embed_passages(self, passages: list[PassageInput]) -> list[list[float]]:
        return [self._vector(f"{p.title} {p.text}") for p in passages]

    async def embed_question(self, question: str) -> list[float]:
        return self._vector(question)

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        for word in _words(text):
            digest = hashlib.sha256(word.encode()).digest()
            vector[int.from_bytes(digest[:4]) % EMBEDDING_DIMENSIONS] += 1.0
        length = math.sqrt(sum(v * v for v in vector))
        # A zero vector has no cosine distance, so text without words points somewhere fixed.
        return [v / length for v in vector] if length else [1.0] + [0.0] * (len(vector) - 1)

    async def stream_text(self, *, instructions: str, prompt: str) -> AsyncIterator[str]:
        """Quote the first sentence of the passage that shares most words with the question."""
        question = prompt.rsplit("Question:", 1)[-1]
        passages = re.findall(r'<passage-\w+ id="(\d+)"[^>]*>\n(.*?)\n</passage', prompt, re.S)
        best = max(passages, key=lambda p: len(_words(p[1]) & _words(question)), default=None)
        if best is None or not _words(best[1]) & _words(question):
            yield "NOT_FOUND"
            return
        number, text = best
        line = max(text.split("\n"), key=lambda t: len(_words(t) & _words(question)))
        for word in f"{line} [{number}]".split(" "):
            yield word + " "

    async def generate_json(
        self, *, instructions: str, prompt: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        question = prompt.rsplit("Question:", 1)[-1]
        if "scores" not in schema["properties"]:
            earlier = re.findall(r"^user: (.*)$", prompt, re.M)
            return {"question": " ".join([*earlier[-1:], question.strip()])}
        passages = re.findall(r'<passage-\w+ id="(\d+)"[^>]*>\n(.*?)\n</passage', prompt, re.S)
        wanted = _words(question)
        return {
            "scores": [
                {"id": int(number), "score": round(10 * len(_words(text) & wanted) / len(wanted))}
                for number, text in passages
                if wanted
            ]
        }
