import pytest

from app.rag.citations import CitedAnswer


def run(pieces, passages=3):
    answer = CitedAnswer(passages)
    shown = [answer.feed(piece) for piece in pieces]
    shown.append(answer.finish())
    assert "".join(shown) == answer.text
    return answer, shown


def test_valid_citations_are_kept():
    answer, _ = run(["Leave is 25 days [1]. ", "Ask early [2][3]."])
    assert answer.text == "Leave is 25 days [1]. Ask early [2][3]."
    assert answer.cited == [1, 2, 3]


def test_citations_to_missing_passages_are_removed():
    answer, _ = run(["Leave is 25 days [1]. Pay is high [9]. Both [2, 7]."])
    assert answer.text == "Leave is 25 days [1]. Pay is high. Both [2]."
    assert answer.cited == [1, 2]


@pytest.mark.parametrize("size", [1, 2, 3, 7])
def test_result_does_not_depend_on_how_the_stream_is_cut(size):
    text = "One [1]. Two [ 2 , 3 ]. Three [12]. A list [a] and [draft] stay."
    answer, _ = run([text[i : i + size] for i in range(0, len(text), size)])
    assert answer.text == "One [1]. Two [2][3]. Three. A list [a] and [draft] stay."


def test_nothing_is_shown_before_the_first_valid_citation():
    answer = CitedAnswer(2)
    assert answer.feed("Leave is 25 days") == ""
    assert answer.feed(" [9]. But 30 for managers ") == ""
    assert answer.feed("[1]. ") == "Leave is 25 days. But 30 for managers [1]."


def test_uncited_answer_is_not_supported():
    answer, shown = run(["I am sure it is 25 days."])
    assert not answer.is_supported
    assert "".join(shown) == ""


def test_refusal():
    for pieces in (["NOT_", "FOUND"], ["NOT_FOUND"], [" NOT_FOUND. See [1]."]):
        answer, shown = run(pieces)
        assert answer.is_refusal
        assert "".join(shown) == ""


def test_ranges_and_arabic_digits():
    answer, _ = run(["Text [1-3]. نص [٢]، نص [١، ٣]."])
    assert answer.text == "Text [1][2][3]. نص [2]، نص [1][3]."


def test_unclosed_bracket_at_the_end():
    answer, _ = run(["Fine [1]. Cut [2"])
    assert answer.text == "Fine [1]. Cut [2"
    assert answer.cited == [1]
