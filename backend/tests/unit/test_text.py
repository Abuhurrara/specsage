from app.rag.text import clean_text, is_arabic, split_by_script


def test_arabic_spelling_variants_match():
    assert split_by_script("الإجَازَة")[1] == split_by_script("الاجازه")[1]


def test_arabic_digits_match_western_digits():
    assert split_by_script("٢٥ يوم")[0].split() == ["25"]


def test_scripts_are_separated_and_stop_words_dropped():
    latin, arabic = split_by_script("معيار ISO 9001 في الشركة")
    assert latin.split() == ["ISO", "9001"]
    assert arabic.split() == ["المعيار", "الشركة"]


def test_clean_text_folds_glyph_forms_but_keeps_meaning():
    assert clean_text("e\ufb03cient ﻻ 5 m²") == "efficient لا 5 m²"
    assert clean_text("a\x00b\ud800c") == "abc"


def test_is_arabic():
    assert is_arabic("ما هي مدة الإجازة؟")
    assert is_arabic("ما هو معيار ISO؟")
    assert not is_arabic("What does إجازة mean here?")
    assert not is_arabic("123?")
