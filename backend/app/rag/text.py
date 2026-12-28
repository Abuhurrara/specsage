"""Text clean-up shared by parsing, search and prompts, for English and Arabic."""

import re
import unicodedata

_PRESENTATION_FORMS = re.compile("[\ufb00-\ufb06\ufb50-\ufdff\ufe70-\ufefc]+")
# Zero-width characters, bidi controls, BOM and soft hyphens: invisible, but they break search
# and can hide instructions from a human reviewer. Unicode "tag" characters do the same.
_INVISIBLE = re.compile(
    "[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]"
)
_CONTROL = re.compile("[\x00-\x08\x0b\x0e-\x1f\x7f\ud800-\udfff]")
_ARABIC_WORD = re.compile(
    "[\u0610-\u061a\u0620-\u065f\u066e-\u06d3\u06d5-\u06dc\u06df-\u06e8\u06ea-\u06ed\u0750-\u077f]+"
)
# "and the", "with the", "for the" and similar are written as part of the next word.
_ARABIC_ARTICLE = re.compile("^(?:[وف]?[بك]?ال|[وف]?لل)(?=.{2})")
_ARABIC_LETTER = re.compile("[\u0620-\u064a\u0671-\u06d3]")
_ARABIC_MARKS = re.compile("[\u0610-\u061a\u0640\u064b-\u065f\u0670\u06d6-\u06ed]")
_ARABIC_FOLD = str.maketrans("أإآٱى", "ااااي")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "0123456789" * 2)

# PostgreSQL ships an Arabic stemmer but no Arabic stop-word list.
_ARABIC_STOP_WORDS = frozenset(
    (
        "من في على الى عن مع هذا هذه ذلك تلك هو هي "
        "هم هل ما ماذا متى اين كيف كم لماذا الذي التي الذين "
        "ان او و ثم لا لم لن قد كل اي بعد قبل "
        "عند بين كان كانت يكون تكون هناك"
    ).split()
)


def clean_text(text: str) -> str:
    """Remove characters that are invisible, unsafe to store, or only visual variants."""
    # Only ligatures and Arabic glyph forms are folded: full NFKC would turn m² into m2.
    text = _PRESENTATION_FORMS.sub(lambda m: unicodedata.normalize("NFKC", m.group()), text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    return _CONTROL.sub("", _INVISIBLE.sub("", text))


def is_arabic(text: str) -> bool:
    """True when most letters are Arabic."""
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and len(_ARABIC_LETTER.findall(text)) * 2 >= len(letters)


def split_by_script(text: str) -> tuple[str, str]:
    """Return (non-Arabic text, normalised Arabic words) for full-text indexing.

    The two parts go through different PostgreSQL stemmers. Arabic spelling variants are
    folded, and every word gets the article "ال", because the stemmer handles that form best:
    "إجازات", "الإجازة" and "بالاجازه" then all share one stem.
    """
    text = text.translate(_ARABIC_DIGITS)
    words = []
    for match in _ARABIC_WORD.finditer(text):
        word = _ARABIC_MARKS.sub("", match.group()).translate(_ARABIC_FOLD)
        if len(word) < 2 or word in _ARABIC_STOP_WORDS:
            continue
        word = "ال" + _ARABIC_ARTICLE.sub("", word)
        if word.endswith("ه") and len(word) > 5:  # a common way to type a final "ة"
            word = word[:-1] + "ة"
        words.append(word)
    return _ARABIC_WORD.sub(" ", text), " ".join(words)
