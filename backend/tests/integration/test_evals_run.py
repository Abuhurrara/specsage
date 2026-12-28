"""The evaluation run with the stand-in AI: it must record truthfully and continue later."""

import pytest

from app.providers.base import ProviderRateLimited
from app.providers.fake import FakeProvider
from evals import run as evals
from evals.scoring import load_questions, score

QUESTIONS = {q.id: q for q in load_questions()}
CHOSEN = [QUESTIONS[i] for i in ("en-annual-leave", "ar-travel-abroad", "no-dental")]


@pytest.fixture
def use(monkeypatch, sessions):
    def use(generator):
        monkeypatch.setattr(evals, "get_generator", lambda: generator)
        return generator

    monkeypatch.setattr(evals, "get_embedder", FakeProvider)
    use(FakeProvider())
    return use


async def test_records_what_the_product_did(use, tmp_path):
    result = await evals.run(CHOSEN, tmp_path)
    outcomes = evals.outcomes_for(CHOSEN, result)
    leave = outcomes["en-annual-leave"]
    assert leave.status == "answered"
    assert ("hr-policy.pdf", 4) in leave.cited
    assert ("hr-policy.pdf", 4) in leave.passages
    assert set(leave.passages) <= set(leave.candidates)
    assert len(leave.candidates) == 20
    assert all(score(q, outcomes[q.id]).passed for q in CHOSEN)


async def test_history_is_used(use, tmp_path):
    question = QUESTIONS["en-follow-up"]
    result = await evals.run([question], tmp_path)
    assert score(question, evals.outcomes_for([question], result)[question.id]).retrieved


async def test_continues_after_a_usage_limit(use, tmp_path):
    class Limited(FakeProvider):
        calls = 0

        async def stream_text(self, *, instructions, prompt):
            self.calls += 1
            if self.calls > 1:
                raise ProviderRateLimited
            async for piece in super().stream_text(instructions=instructions, prompt=prompt):
                yield piece

    use(Limited())
    with pytest.raises(evals.Stopped):
        await evals.run(CHOSEN, tmp_path)
    [saved] = tmp_path.iterdir()
    assert len(evals.Run.model_validate_json(saved.read_text()).outcomes) == 1

    again = use(Limited())
    again.calls = -1  # enough for the one answer that is left
    assert len((await evals.run(CHOSEN, tmp_path)).outcomes) == 3
    assert again.calls == 0


async def test_a_skipped_scoring_step_is_not_counted(use, tmp_path):
    """The product falls back to simpler ranking, which would measure something else."""

    class NoScores(FakeProvider):
        async def generate_json(self, **_):
            raise ProviderRateLimited

    use(NoScores())
    with pytest.raises(evals.Stopped):
        await evals.run(CHOSEN, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_fingerprint_follows_the_settings(settings):
    before = evals.fingerprint(evals.describe(settings, FakeProvider()))
    changed = settings.model_copy(update={"max_passages": 3})
    assert evals.fingerprint(evals.describe(changed, FakeProvider())) != before


def test_no_secrets_in_saved_settings(settings):
    secret = settings.model_copy(update={"gemini_api_key": "very-secret", "ai_provider": "gemini"})
    assert "secret" not in str(evals.describe(secret, FakeProvider()))
