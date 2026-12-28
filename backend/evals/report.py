"""Turn saved outcomes into docs/evals.md."""

from collections.abc import Callable, Sequence
from datetime import date

from app.rag.text import is_arabic
from evals.run import Run, outcomes_for
from evals.scoring import Question, Score, score, share

Pair = tuple[Question, Score]

_METRICS: list[tuple[str, Callable[[Score], bool | None]]] = [
    ("Search: right page in the first five results", lambda s: s.in_top_five),
    ("Retrieval hit rate: right page given to the model", lambda s: s.retrieved),
    ("Answer states the expected facts", lambda s: s.facts_correct),
    ("Answer cites the right page", lambda s: s.source_cited),
    ("Answer is in the language of the question", lambda s: s.right_language),
    ("Correct refusals", lambda s: s.refused),
]


def summary(questions: Sequence[Question], result: Run) -> str:
    """The table of results."""
    outcomes = outcomes_for(list(questions), result)
    pairs = [(q, score(q, outcomes[q.id])) for q in questions if q.id in outcomes]
    english = [pair for pair in pairs if not is_arabic(pair[0].question)]
    arabic = [pair for pair in pairs if is_arabic(pair[0].question)]
    lines = [
        "| Measure | All | English questions | Arabic questions |",
        "| --- | --- | --- | --- |",
    ]
    for title, pick in _METRICS:
        cells = [_rate(*share([pick(s) for _, s in group])) for group in (pairs, english, arabic)]
        lines.append(f"| {title} | {' | '.join(cells)} |")
    cells = [
        _rate(sum(s.correct_citations for _, s in group), sum(s.citations for _, s in group))
        for group in (pairs, english, arabic)
    ]
    lines.insert(
        -1, f"| Citation correctness: citations that point to a right page | {' | '.join(cells)} |"
    )
    cells = [_rate(*share([s.passed for _, s in group])) for group in (pairs, english, arabic)]
    lines.append(f"| **Everything right** | {' | '.join(cells)} |")
    return "\n".join(lines)


def full_report(questions: Sequence[Question], result: Run, today: date) -> str:
    outcomes = outcomes_for(list(questions), result)
    if missing := [q.id for q in questions if q.id not in outcomes]:
        raise ValueError(f"{len(missing)} questions have no result yet")
    if "fake" in (result.settings["provider"], result.settings["embedding_model"].split(":")[0]):
        raise ValueError("results of the stand-in AI say nothing about quality")
    pairs = [(q, score(q, outcomes[q.id])) for q in questions]
    answerable = sum(q.is_answerable for q in questions)
    failed = [(q, s) for q, s in pairs if not s.passed]
    settings = "\n".join(f"| `{k}` | {v} |" for k, v in result.settings.items())
    details = "\n".join(f"| `{q.id}` | {_cell(q.question)} | {_verdict(s)} |" for q, s in pairs)
    mistakes = "\n\n".join(
        f"**`{q.id}`** {_problem(s)}\n\n> {' '.join(outcomes[q.id].answer.split())}"
        for q, s in failed
    )
    return f"""# Answer quality

Measured on {today.isoformat()} by running `python -m evals --report`. This file is written by that
command. Do not edit the numbers by hand.

{len(questions)} questions. The documents answer {answerable} of them and do not answer the other
{len(questions) - answerable}.

{summary(questions, result)}

## What was measured

Each question went through the same code that answers users. Scoring uses fixed rules, not
another AI: the expected facts must appear in the answer, and the citations must point to
pages that are known to hold them.

The documents are in `backend/evals/documents`: a handbook, a product manual and an Arabic
travel policy, all about a fictional company, and the full RFC 7519.

## Limits of these numbers

- This is a small set. One question changes a result by several points.
- The questions were written by the same people as the product, for clean documents. Your
  own documents can give different results.
- A correct answer in unexpected words can count as wrong, and a wrong detail next to the
  expected fact can go unnoticed.
- The models do not always give the same answer twice.

## Mistakes

{mistakes or "None in this run."}

## Every question

| Id | Question | Result |
| --- | --- | --- |
{details}

## Settings

| Setting | Value |
| --- | --- |
{settings}
"""


def _rate(correct: int, total: int) -> str:
    return f"{correct / total:.0%} ({correct}/{total})" if total else "-"


def _verdict(s: Score) -> str:
    return "Right" if s.passed else _problem(s)


def _problem(s: Score) -> str:
    if s.refused is False:
        return "Answered, but the documents hold no answer"
    if not s.answered:
        return "Not found" if s.retrieved else "Not found, because the page was not retrieved"
    problems = [
        text
        for ok, text in (
            (s.facts_correct, "expected fact missing"),
            (s.source_cited, "right page not cited"),
            (s.right_language, "wrong language"),
        )
        if not ok
    ]
    return ", ".join(problems).capitalize()


def _cell(text: str) -> str:
    return text.replace("|", "\\|")
