from datetime import date

import pytest

from app.rag.chunking import chunk_blocks
from app.rag.parsing import parse_document
from app.rag.text import is_arabic
from evals.report import full_report, summary
from evals.run import Run, _key
from evals.scoring import DOCUMENTS, Outcome, Question, load_questions, normalize, score

QUESTIONS = load_questions()
PAGE = ("policy.pdf", 4)
OTHER = ("policy.pdf", 9)


def question(facts=(("25",),), **changes):
    source = {"document": PAGE[0], "page": PAGE[1], "quote": "25 days"}
    return Question.model_validate(
        {"id": "q", "question": "How many days?", "sources": [source], "facts": facts, **changes}
    )


UNANSWERABLE = question(facts=(), sources=[])


def outcome(answer="You get 25 days. [1]", **changes):
    values = {
        "status": "answered",
        "answer": answer,
        "cited": [PAGE],
        "candidates": [PAGE],
        "passages": [PAGE],
        "best_similarity": 0.8,
    }
    return Outcome.model_validate({**values, **changes})


NOT_FOUND = outcome("I could not find it.", status="not_found", cited=[], passages=[])


# The questions


def test_the_set_covers_what_it_should():
    assert len(QUESTIONS) >= 30
    assert len({q.id for q in QUESTIONS}) == len(QUESTIONS)
    arabic = [q for q in QUESTIONS if is_arabic(q.question)]
    for group in (QUESTIONS, arabic):
        assert sum(q.is_answerable for q in group) >= 10
        assert sum(not q.is_answerable for q in group) >= 4
    assert all(bool(q.facts) == q.is_answerable for q in QUESTIONS)


@pytest.fixture(scope="module")
def pages():
    """The text of every passage, by document and page, exactly as the product splits it."""
    found: dict[tuple[str, int | None], str] = {}
    for file in DOCUMENTS.glob("*.pdf"):
        parsed = parse_document(file.read_bytes(), "pdf", max_pages=300, max_chars=10**6)
        for chunk in chunk_blocks(parsed.blocks, max_chars=1400, overlap_chars=200):
            key = (file.name, chunk.page)
            found[key] = f"{found.get(key, '')} {normalize(chunk.content)}"
    return found


@pytest.mark.parametrize("item", [q for q in QUESTIONS if q.is_answerable], ids=lambda q: q.id)
def test_the_expected_pages_hold_the_answer(item, pages):
    for source in item.sources:
        assert normalize(source.quote) in pages[(source.document, source.page)]
    for page in item.also_correct:
        assert (page.document, page.page) in pages


# Scoring


def test_a_right_answer():
    result = score(question(), outcome())
    assert result.passed
    assert (result.citations, result.correct_citations) == (1, 1)


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"answer": "You get 28 days. [1]"}, "facts_correct"),
        ({"cited": [OTHER]}, "source_cited"),
        ({"answer": "تحصل على 25 يومًا. [1]"}, "right_language"),
        ({"status": "not_found"}, "answered"),
    ],
)
def test_each_mistake_is_noticed(changes, field):
    result = score(question(), outcome(**changes))
    assert getattr(result, field) is False
    assert not result.passed


def test_retrieval_is_scored_separately_from_the_answer():
    lost = score(question(), outcome(candidates=[OTHER] * 5 + [PAGE], passages=[OTHER]))
    assert (lost.in_top_five, lost.retrieved, lost.facts_correct) == (False, False, True)


def test_every_source_is_needed():
    sources = [{"document": d, "page": p, "quote": "x"} for d, p in (PAGE, OTHER)]
    both = question(sources=sources)
    assert not score(both, outcome()).source_cited
    assert not score(both, outcome()).retrieved
    assert score(both, outcome(cited=[OTHER, PAGE])).source_cited


def test_wrong_citations_count_even_when_the_right_one_is_there():
    result = score(question(), outcome(cited=[PAGE, OTHER]))
    assert (result.source_cited, result.citations, result.correct_citations) == (True, 2, 1)
    also = question(also_correct=[{"document": OTHER[0], "page": OTHER[1]}])
    assert score(also, outcome(cited=[PAGE, OTHER])).correct_citations == 2


def test_refusals():
    assert score(UNANSWERABLE, NOT_FOUND).passed
    assert not score(UNANSWERABLE, outcome()).passed
    assert score(UNANSWERABLE, NOT_FOUND).answered is None
    assert score(question(), NOT_FOUND).refused is None


@pytest.mark.parametrize(
    ("answer", "fact", "found"),
    [
        ("125 days", "25", False),
        ("25 days", "5", False),
        ("2.5 times", "5", False),
        ("2.5 times", "2", False),
        ("Up to 25.", "25", True),
        ("You get days. [25]", "25", False),
        ("It costs 10,000 euros", "10000", True),
        ("المدة ٢٥ يوما", "25", True),
        ("ثلاثة أسابيع", "ثلاثه اسابيع", True),
        ("the Wi\u2011Fi module", "wi-fi", True),
    ],
)
def test_facts_are_matched_as_whole_numbers_and_spelling_variants(answer, fact, found):
    assert score(question(facts=[[fact]]), outcome(answer)).facts_correct is found


# The report


def run_with(outcomes, provider="gemini"):
    settings = {"provider": provider, "embedding_model": f"{provider}:model"}
    return Run(fingerprint="x", settings=settings, outcomes=outcomes)


def test_report_shows_rates_and_mistakes():
    questions = [question(), question(id="r"), UNANSWERABLE.model_copy(update={"id": "u"})]
    outcomes = [outcome(), outcome("You get 28 days. [1]"), NOT_FOUND]
    result = run_with({_key(q): o for q, o in zip(questions, outcomes, strict=True)})
    report = full_report(questions, result, date(2026, 1, 2))
    assert "| Answer states the expected facts | 50% (1/2) | 50% (1/2) | - |" in report
    assert "| Correct refusals | 100% (1/1) |" in report
    assert "| **Everything right** | 67% (2/3) |" in report
    assert "**`r`** Expected fact missing" in report
    assert "28 days" in report
    assert "2026-01-02" in report


def test_no_report_from_incomplete_or_stand_in_results():
    with pytest.raises(ValueError, match="no result yet"):
        full_report([question()], run_with({}), date(2026, 1, 2))
    fake = run_with({_key(question()): outcome()}, provider="fake")
    with pytest.raises(ValueError, match="stand-in"):
        full_report([question()], fake, date(2026, 1, 2))


def test_a_changed_question_does_not_keep_its_old_result():
    result = run_with({_key(question()): outcome()})
    assert "100% (1/1)" in summary([question()], result)
    assert "100%" not in summary([question(question="How many weeks?")], result)
