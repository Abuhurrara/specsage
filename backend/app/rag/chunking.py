"""Split a parsed document into passages for retrieval.

Rules, in order of importance:
1. A passage belongs to one section and one page, so its citation is exact.
2. Break between paragraphs when possible, otherwise between sentences.
3. Neighbouring passages on a page share a few whole sentences of overlap.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from app.rag.parsing import Block

_MAX_SECTION_CHARS = 300
_BOUNDARY = re.compile(r"[.!?؟۔…]+[\"'”’»)\]]*\s+")
_ABBREVIATION = re.compile(
    r"(?:\b(?:e\.g|i\.e|etc|vs|cf|al|Mr|Mrs|Ms|Dr|Prof|Inc|Ltd|Co|Corp|St|No|Fig|Sec|Art|approx)"
    r"|\b[A-Z]|^\(?\d{1,2}|^\(?[a-z])\.$"
)
_SECTION_NUMBER = re.compile(r"^(?:Appendix )?([\dA-Z]{1,2}(?:\.\d{1,2})*)\.?\s")
_SENTENCE_END = re.compile(r"[.!?؟۔…:;؛][\"'”’»)\]]*$")


@dataclass(frozen=True)
class Chunk:
    content: str
    page: int | None
    section: str | None


@dataclass(frozen=True)
class _Sentence:
    text: str
    page: int | None
    section: str | None
    starts_paragraph: bool


def split_sentences(text: str) -> list[str]:
    sentences, start = [], 0
    for match in _BOUNDARY.finditer(text):
        candidate = text[start : match.end()].strip()
        if _ABBREVIATION.search(candidate):
            continue
        sentences.append(candidate)
        start = match.end()
    if rest := text[start:].strip():
        sentences.append(rest)
    return sentences


def chunk_blocks(blocks: list[Block], *, max_chars: int, overlap_chars: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    current: list[_Sentence] = []
    fresh = False  # whether `current` holds anything beyond overlap

    def emit(next_section: str | None = None) -> None:
        if fresh and not _is_only_heading(current, next_section):
            chunks.append(Chunk(_join(current), current[0].page, current[0].section))

    for sentence in _split_long(_sentences(blocks), max_chars):
        if current and (sentence.page, sentence.section) != (current[0].page, current[0].section):
            emit(sentence.section)
            current, fresh = [], False
        elif current and _length([*current, sentence]) > max_chars:
            emit()
            current = _overlap(current, min(overlap_chars, max_chars - len(sentence.text) - 1))
            fresh = False
        elif fresh and sentence.starts_paragraph and _length(current) > max_chars * 0.75:
            emit()
            current, fresh = [], False
        current.append(sentence)
        fresh = True
    emit()
    return chunks


def _sentences(blocks: list[Block]) -> list[_Sentence]:
    """Flatten blocks into sentences that know their page and section."""
    result: list[_Sentence] = []
    path: list[tuple[int, str]] = []
    for block in blocks:
        if block.heading_level:
            path = [
                (level, title)
                for level, title in path
                if level < block.heading_level and _can_contain(title, block.text)
            ]
            path.append((block.heading_level, block.text))
        section = " › ".join(title for _, title in path)[:_MAX_SECTION_CHARS] or None
        if block.heading_level:
            # Headings stay in the text too, so a wrongly detected one never loses content.
            result.append(_Sentence(block.text, block.page, section, True))
            continue
        parts = split_sentences(block.text)
        if parts and result and _runs_over_page(result[-1], block, section):
            # A sentence that crosses a page break is cited on the page where it starts.
            last = result.pop()
            joined = f"{last.text} {parts.pop(0)}"
            result.append(_Sentence(joined, last.page, last.section, last.starts_paragraph))
        for index, text in enumerate(parts):
            result.append(_Sentence(text, block.page, section, index == 0))
    return result


def _can_contain(parent: str, child: str) -> bool:
    """ "10.1" cannot contain "10.2.1", even when the heading for "10.2" was not recognised."""
    outer, inner = _SECTION_NUMBER.match(parent), _SECTION_NUMBER.match(child)
    if not outer or not inner or "." not in inner.group(1):
        return True
    return inner.group(1).startswith(outer.group(1) + ".")


def _runs_over_page(last: _Sentence, block: Block, section: str | None) -> bool:
    return (
        last.page is not None
        and block.page == last.page + 1
        and last.section == section
        and not _SENTENCE_END.search(last.text)
        and not block.text[0].isupper()
        and not block.text[0].isdigit()
        and block.text[0].isalpha()
        # The heading itself is the last sentence when a section starts at the page bottom.
        and not (section or "").endswith(last.text)
    )


def _split_long(sentences: list[_Sentence], max_chars: int) -> Iterator[_Sentence]:
    """Break sentences longer than a whole passage, such as big tables, between words."""
    for sentence in sentences:
        text, first = sentence.text, sentence.starts_paragraph
        while len(text) > max_chars:
            cut = text.rfind(" ", 1, max_chars + 1)
            cut = cut if cut > 0 else max_chars
            yield _Sentence(text[:cut].strip(), sentence.page, sentence.section, first)
            text, first = text[cut:].strip(), False
        if text:
            yield _Sentence(text, sentence.page, sentence.section, first)


def _is_only_heading(sentences: list[_Sentence], next_section: str | None) -> bool:
    """A heading right before its first subheading. The section path of that passage has it too."""
    section = sentences[0].section or ""
    return (next_section or "").startswith(f"{section} › ") and section.endswith(_join(sentences))


def _join(sentences: list[_Sentence]) -> str:
    text = ""
    for sentence in sentences:
        separator = "" if not text else "\n" if sentence.starts_paragraph else " "
        text += separator + sentence.text
    return text


def _length(sentences: list[_Sentence]) -> int:
    return sum(len(s.text) + 1 for s in sentences) - 1


def _overlap(sentences: list[_Sentence], budget: int) -> list[_Sentence]:
    """The last whole sentences that fit in the budget."""
    kept: list[_Sentence] = []
    for sentence in reversed(sentences):
        if _length([sentence, *kept]) > budget:
            break
        kept.insert(0, sentence)
    return kept
