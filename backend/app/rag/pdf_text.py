"""Extract page text from a PDF, with correct reading order for Arabic.

A PDF stores where each glyph is drawn, not the order in which it is read. Common extractors
either move numbers inside right-to-left lines or reverse joined letters such as "لا", which
changes the meaning of a policy or breaks search. Glyph positions are reliable, so lines that
contain Arabic are rebuilt from them here.
"""

import io
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from pdfminer.converter import PDFPageAggregator
from pdfminer.layout import LAParams, LTChar, LTLayoutContainer, LTTextBox, LTTextLine
from pdfminer.pdfdocument import PDFDocument
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfparser import PDFParser
from pdfminer.pdftypes import resolve1
from pdfminer.utils import decode_text

from app.rag.text import is_arabic

_NUMBER_JOINERS = set(".,:/-%٫٬")
_WORD_GAP = 0.18  # of the font size; a wider gap between glyphs is a space
_SWAP_BRACKETS = str.maketrans("()[]{}«»", ")(][}{»«")


@dataclass
class _Glyph:
    text: str
    x0: float
    x1: float
    size: float
    kind: str = field(init=False)  # R: Arabic, L: Latin, N: number, -: neutral

    def __post_init__(self) -> None:
        self.kind = _kind(self.text)


def open_pdf(data: bytes) -> PDFDocument:
    return PDFDocument(PDFParser(io.BytesIO(data)))


class _Device(PDFPageAggregator):
    """Honours /ActualText, where a PDF spells out glyphs whose font has no text mapping."""

    def __init__(self, resources: PDFResourceManager) -> None:
        super().__init__(resources, laparams=LAParams())
        self._spans: list[tuple[str | None, LTLayoutContainer, int]] = []

    def begin_tag(self, tag: Any, props: Any = None) -> None:
        text = None
        if isinstance(props, dict) and isinstance(raw := resolve1(props.get("ActualText")), bytes):
            text = decode_text(raw)
        self._spans.append((text, self.cur_item, len(self.cur_item._objs)))

    def end_tag(self) -> None:
        if not self._spans:
            return
        text, container, start = self._spans.pop()
        if text is None or container is not self.cur_item:
            return
        span = container._objs[start:]
        glyphs = [item for item in span if isinstance(item, LTChar)]
        if not glyphs or len(glyphs) != len(span):
            return
        first = glyphs[0]
        if any(abs(g.y0 - first.y0) > first.size for g in glyphs):
            return  # the span covers several lines, so it has no single position
        first._text = text
        first.set_bbox(
            (
                min(g.x0 for g in glyphs),
                min(g.y0 for g in glyphs),
                max(g.x1 for g in glyphs),
                max(g.y1 for g in glyphs),
            )
        )
        del container._objs[start + 1 :]


def extract_pages(document: PDFDocument) -> Iterator[str]:
    resources = PDFResourceManager()
    device = _Device(resources)
    interpreter = PDFPageInterpreter(resources, device)
    for page in PDFPage.create_pages(document):
        interpreter.process_page(page)
        boxes = [box for box in device.get_result() if isinstance(box, LTTextBox)]
        if is_arabic("".join(box.get_text() for box in boxes)):
            # The library assumes columns start on the left. Read Arabic from top to bottom.
            boxes.sort(key=lambda box: (-box.y1, -box.x1))
        texts = [
            "\n".join(_line_text(line) for line in box if isinstance(line, LTTextLine))
            for box in boxes
        ]
        # Each box is a paragraph or heading, so keep a blank line between them.
        yield "\n\n".join(texts)


def _line_text(line: LTTextLine) -> str:
    glyphs = [
        _Glyph(item.get_text(), item.x0, item.x1, item.size)
        for item in line
        if isinstance(item, LTChar)
    ]
    if not any(glyph.kind == "R" for glyph in glyphs):
        return line.get_text().rstrip("\n")
    return reading_order(glyphs)


def reading_order(glyphs: list[_Glyph]) -> str:
    """Turn drawn glyphs, in any order, into the text as a person reads it."""
    glyphs = _add_spaces(_attach_marks(sorted(glyphs, key=lambda g: (g.x0, g.x1))))
    arabic = sum(g.kind == "R" for g in glyphs)
    latin = sum(g.kind == "L" for g in glyphs)
    rtl_line = arabic >= latin
    # In a right-to-left line everything except Arabic runs left to right, and vice versa.
    embedded = _runs(glyphs, {"L", "N"} if rtl_line else {"R"})
    if rtl_line:
        ordered = [g for run in reversed(embedded) for g in run]
    else:
        ordered = [g for run in embedded for g in (reversed(run) if run[0].kind == "R" else run)]
    text = "".join(g.text for g in ordered)
    # Some PDFs store the drawn bracket shape, which is mirrored in right-to-left text.
    if rtl_line and _brackets_are_mirrored(text):
        text = text.translate(_SWAP_BRACKETS)
    return " ".join(text.split())


def _kind(text: str) -> str:
    for char in text:
        direction = unicodedata.bidirectional(char)
        if direction in ("R", "AL"):
            return "R"
        if direction == "L":
            return "L"
        if direction in ("EN", "AN"):
            return "N"
    return "-"


def _attach_marks(glyphs: list[_Glyph]) -> list[_Glyph]:
    """Join vowel marks, which are drawn above or below a letter, to that letter."""
    is_mark = [bool(g.text) and all(unicodedata.combining(c) for c in g.text) for g in glyphs]
    letters = [g for g, mark in zip(glyphs, is_mark, strict=True) if not mark]
    bases = [g for g in letters if g.kind == "R"]
    for glyph, mark in zip(glyphs, is_mark, strict=True):
        if mark and bases:
            centre = (glyph.x0 + glyph.x1) / 2
            base = min(bases, key=lambda g: abs((g.x0 + g.x1) / 2 - centre))
            base.text += glyph.text
    return letters


def _add_spaces(glyphs: list[_Glyph]) -> list[_Glyph]:
    result: list[_Glyph] = []
    for glyph in glyphs:
        if result:
            previous = result[-1]
            gap = glyph.x0 - previous.x1
            if gap > _WORD_GAP * glyph.size and glyph.text.strip() and previous.text.strip():
                result.append(_Glyph(" ", previous.x1, glyph.x0, glyph.size))
        result.append(glyph)
    return result


def _runs(glyphs: list[_Glyph], kinds: set[str]) -> list[list[_Glyph]]:
    """Group glyphs of the embedded direction; every other glyph is a run of its own.

    Spaces and punctuation join a run only when they sit inside it, so "ISO 9001" and "9:00"
    stay together while the full stop that ends a sentence does not.
    """
    runs: list[list[_Glyph]] = []
    index = 0
    while index < len(glyphs):
        if glyphs[index].kind not in kinds:
            runs.append([glyphs[index]])
            index += 1
            continue
        end = index  # last glyph known to belong to the run
        probe = index + 1
        while probe < len(glyphs) and (glyphs[probe].kind in kinds or glyphs[probe].kind == "-"):
            if glyphs[probe].kind in kinds:
                between = glyphs[end + 1 : probe]
                only_numbers = glyphs[end].kind == glyphs[probe].kind == "N"
                if only_numbers and any(g.text not in _NUMBER_JOINERS for g in between):
                    break  # two separate numbers follow the direction of the line
                end = probe
            probe += 1
        runs.append(glyphs[index : end + 1])
        index = end + 1
    return runs


def _brackets_are_mirrored(text: str) -> bool:
    for opening, closing in ("()", "[]", "«»"):
        first_open, first_close = text.find(opening), text.find(closing)
        if first_close >= 0 and first_open > first_close:
            return True
    return False
