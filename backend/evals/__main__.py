import argparse
import asyncio
import os
import sys
from datetime import UTC, datetime

from evals.report import full_report, summary
from evals.run import BACKEND, Stopped, outcomes_for, run, use_eval_database
from evals.scoring import FOLDER, load_questions, score


def main() -> None:
    parser = argparse.ArgumentParser(prog="evals", description="Measure answer quality.")
    parser.add_argument("--report", action="store_true", help="write docs/evals.md")
    parser.add_argument(
        "--rpm", type=int, default=10, help="AI requests per minute, for free tiers (default 10)"
    )
    options = parser.parse_args()
    os.environ["AI_REQUESTS_PER_MINUTE"] = str(options.rpm)

    questions = load_questions()
    use_eval_database()
    progress = FOLDER / "progress"
    progress.mkdir(exist_ok=True)
    try:
        result = asyncio.run(run(questions, progress))
    except Stopped as exc:
        sys.exit(f"{exc}\nFinished questions are saved. Run the same command later to continue.")

    outcomes = outcomes_for(questions, result)
    print("\n" + summary(questions, result))
    for question in questions:
        if question.id in outcomes and not score(question, outcomes[question.id]).passed:
            print(f"wrong: {question.id}")
    if len(outcomes) < len(questions):
        sys.exit("Some questions failed. Run the same command again to repeat only those.")
    if options.report:
        try:
            text = full_report(questions, result, datetime.now(UTC).date())
        except ValueError as exc:
            sys.exit(f"No report: {exc}.")
        (BACKEND.parent / "docs/evals.md").write_text(text, encoding="utf-8")
        print("Wrote docs/evals.md")


if __name__ == "__main__":
    main()
