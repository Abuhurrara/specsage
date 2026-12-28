"""The questions and how an answer is scored. No AI is involved in the scoring."""

import json
import re
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.rag.text import clean_text, is_arabic

FOLDER = Path(__file__).parent
DOCUMENTS = FOLDER / "documents"

_ARABIC_MARKS = re.compile("[\u0640\u064b-\u065f\u0670]")
_FOLD = str.maketrans("أإآٱىة٠١٢٣٤٥٦٧٨٩٫٬‑–", "ااااي" + "ه" + "0123456789" + ".,--")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Page(_Strict):
    document: str
    page: int


class Source(Page):
    quote: str  # proves that the page holds the answer; checked by the tests


class Turn(_Strict):
    role: Literal["user", "assistant"]
    text: str


class Question(_Strict):
    id: str
    question: str
    sources: tuple[Source, ...]  # every one is needed; empty when there is no answer
    facts: tuple[tuple[str, ...], ...]  # each fact with its accepted spellings
    also_correct: tuple[Page, ...] = ()  # other pages that state the same
    history: tuple[Turn, ...] = ()

    @property
    def is_answerable(self) -> bool:
        return bool(self.sources)

    @property
    def pages(self) -> set[tuple[str, int]]:
        return {(s.document, s.page) for s in self.sources}


class Outcome(BaseModel):
    """What the product did with one question. Pages are (document, page) pairs."""

    status: Literal["answered", "not_found"]
    answer: str
    cited: list[tuple[str, int | None]]
    candidates: list[tuple[str, int | None]]  # found by the search, best first
    passages: list[tuple[str, int | None]]  # given to the model that writes the answer
    best_similarity: float


class Score(BaseModel):
    """Answerable questions fill the first group, the others only `refused`."""

    in_top_five: bool | None = None  # every needed page is among the first five candidates
    retrieved: bool | None = None  # every needed page reached the model
    answered: bool | None = None
    facts_correct: bool | None = None
    source_cited: bool | None = None  # every needed page is cited
    right_language: bool | None = None
    citations: int = 0
    correct_citations: int = 0

    refused: bool | None = None

    @property
    def passed(self) -> bool:
        if self.refused is not None:
            return self.refused
        return bool(self.facts_correct and self.source_cited and self.right_language)


def load_questions() -> list[Question]:
    items = json.loads((FOLDER / "questions.json").read_text(encoding="utf-8"))
    return [Question.model_validate(item) for item in items]


def score(question: Question, outcome: Outcome) -> Score:
    answered = outcome.status == "answered"
    if not question.is_answerable:
        return Score(refused=not answered)
    accepted = question.pages | {(p.document, p.page) for p in question.also_correct}
    return Score(
        in_top_five=question.pages <= set(outcome.candidates[:5]),
        retrieved=question.pages <= set(outcome.passages),
        answered=answered,
        facts_correct=answered and all(_states(outcome.answer, f) for f in question.facts),
        source_cited=answered and question.pages <= set(outcome.cited),
        right_language=answered and is_arabic(outcome.answer) == is_arabic(question.question),
        citations=len(outcome.cited),
        correct_citations=sum(page in accepted for page in outcome.cited),
    )


def normalize(text: str) -> str:
    text = _ARABIC_MARKS.sub("", clean_text(text)).translate(_FOLD).lower().replace("’", "'")
    text = re.sub(r"\[\d+\]", " ", text)  # a citation number is not a fact
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    return " ".join(text.split())


def _states(answer: str, spellings: Iterable[str]) -> bool:
    text = normalize(answer)
    return any(_contains(text, normalize(spelling)) for spelling in spellings)


def _contains(text: str, wanted: str) -> bool:
    # "5" must not be found in "25" or in "2.5".
    before = r"(?<!\d)(?<!\d\.)" if wanted[0].isdigit() else ""
    after = r"(?!\.?\d)" if wanted[-1].isdigit() else ""
    return re.search(before + re.escape(wanted) + after, text) is not None


def share(values: Sequence[bool | None]) -> tuple[int, int]:
    """How many are true, out of those that apply."""
    applicable = [value for value in values if value is not None]
    return sum(applicable), len(applicable)
