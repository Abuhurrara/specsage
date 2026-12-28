"""Turn an uploaded PDF, DOCX or TXT file into blocks of text with page and section."""

import io
import re
import zipfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

from app.rag.text import clean_text

FileType = Literal["pdf", "docx", "txt"]

_DOCX_MAIN_PART = "word/document.xml"
_MAX_UNZIPPED_BYTES = 200 * 1024 * 1024
_MIN_CHARS_PER_PAGE = 10
_UNMAPPED_GLYPH = re.compile(r"\(cid:\d+\)|\x00")
_MAX_UNREADABLE_SHARE = 0.02


class DocumentError(Exception):
    """The file cannot be processed. The message is shown to the user."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(code, message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Block:
    """A heading or paragraph, in reading order."""

    text: str
    page: int | None = None
    heading_level: int = 0  # 0 means body text


@dataclass(frozen=True)
class ParsedDocument:
    blocks: list[Block]
    page_count: int | None


def detect_file_type(data: bytes) -> FileType:
    """Identify a file from its content. The file name is never trusted."""
    if b"%PDF-" in data[:1024]:
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if _DOCX_MAIN_PART in archive.namelist():
                    if sum(entry.file_size for entry in archive.infolist()) > _MAX_UNZIPPED_BYTES:
                        raise DocumentError("file_too_large", "The document is too large to open.")
                    return "docx"
        except zipfile.BadZipFile:
            pass
        raise DocumentError("unsupported_file_type", "Only PDF, DOCX and TXT files are supported.")
    decode_text(data)
    return "txt"


def decode_text(data: bytes) -> str:
    encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError:
        text = "\x00"
    if "\x00" in text:
        raise DocumentError(
            "unsupported_file_type",
            "Only PDF, DOCX and TXT files are supported. Text files must be saved as UTF-8.",
        )
    return text


def parse_document(
    data: bytes, file_type: FileType, *, max_pages: int, max_chars: int
) -> ParsedDocument:
    if file_type == "pdf":
        parsed = _parse_pdf(data, max_pages, max_chars)
    elif file_type == "docx":
        parsed = _parse_docx(data)
    else:
        parsed = _parse_txt(data, max_pages)

    if not any(block.text.strip() for block in parsed.blocks):
        raise DocumentError("empty_document", "The document contains no text.")
    if sum(len(block.text) for block in parsed.blocks) > max_chars:
        raise DocumentError("document_too_long", f"The document is over {max_chars:,} characters.")
    return parsed


# PDF


def _parse_pdf(data: bytes, max_pages: int, max_chars: int) -> ParsedDocument:
    from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect
    from pdfminer.pdfpage import PDFPage

    from app.rag.pdf_text import extract_pages, open_pdf

    try:
        document = open_pdf(data)
        _check_page_count(sum(1 for _ in PDFPage.create_pages(document)), max_pages)
        pages, total = [], 0
        for text in extract_pages(document):
            total += len(text)
            if total > max_chars:
                raise DocumentError(
                    "document_too_long", f"The document is over {max_chars:,} characters."
                )
            pages.append(text)
    except DocumentError:
        raise
    except (PDFPasswordIncorrect, PDFEncryptionError) as exc:
        raise DocumentError(
            "encrypted_pdf", "The PDF is password protected. Remove the password and try again."
        ) from exc
    except Exception as exc:  # malformed files fail in many ways inside the PDF library
        raise DocumentError(
            "corrupt_file", "The PDF could not be read. It may be damaged."
        ) from exc

    if not pages:
        raise DocumentError("corrupt_file", "The PDF has no pages.")
    if all(len("".join(text.split())) < _MIN_CHARS_PER_PAGE for text in pages):
        raise DocumentError(
            "scanned_pdf",
            "This PDF has no selectable text, so it is probably a scan. "
            "Run it through OCR (text recognition) and upload it again.",
        )
    unreadable = sum(len(_UNMAPPED_GLYPH.findall(text)) for text in pages)
    if unreadable > _MAX_UNREADABLE_SHARE * total:
        raise DocumentError(
            "unreadable_text",
            "The text in this PDF cannot be read reliably because its fonts lack character data. "
            "Export it again from the original program, or run it through OCR.",
        )
    pages = [_UNMAPPED_GLYPH.sub("\ufffd", text) for text in pages]
    return ParsedDocument(_blocks_from_pages(pages), len(pages))


# DOCX


def _parse_docx(data: bytes) -> ParsedDocument:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    def read(container: object) -> Iterator[Block]:
        for item in container.iter_inner_content():  # type: ignore[attr-defined]
            if isinstance(item, Paragraph):
                text = " ".join(clean_text(item.text).split())
                if text:
                    yield Block(text, heading_level=_docx_heading_level(item))
            elif isinstance(item, Table):
                for row in item.rows:
                    cells: list[str] = []
                    seen = set()
                    for cell in row.cells:  # merged cells are returned more than once
                        if cell._tc not in seen:
                            seen.add(cell._tc)
                            cells.append(" ".join(clean_text(cell.text).split()))
                    if any(cells):
                        yield Block(" | ".join(cells))

    try:
        blocks = list(read(docx.Document(io.BytesIO(data))))
    except Exception as exc:  # python-docx surfaces lxml, zip and key errors directly
        raise DocumentError(
            "corrupt_file", "The Word document could not be read. It may be damaged."
        ) from exc
    # Word decides page breaks when it renders, so the file has no reliable page numbers.
    return ParsedDocument(blocks, None)


def _docx_heading_level(paragraph: object) -> int:
    style = paragraph.style  # type: ignore[attr-defined]
    name = (style.name or "") if style is not None else ""
    if name == "Title":
        return 1
    match = re.fullmatch(r"Heading ([1-9])", name)
    return int(match.group(1)) if match else 0


# TXT


def _parse_txt(data: bytes, max_pages: int) -> ParsedDocument:
    pages = decode_text(data).split("\f")
    while len(pages) > 1 and not pages[-1].strip():
        pages.pop()
    if len(pages) == 1:
        return ParsedDocument(_blocks_from_pages(pages, numbered=False), None)
    _check_page_count(len(pages), max_pages)
    return ParsedDocument(_blocks_from_pages(pages), len(pages))


# Plain text to blocks, shared by PDF and TXT

_NUMBERED_HEADING = re.compile(r"^(?:Appendix )?(\d{1,2}|[A-Z])((?:\.\d{1,2})*)\.?\s+(\S.*)$")
_MARKDOWN_HEADING = re.compile(r"^(#{1,6})\s+(\S.*)$")
_WORD_HEADING = re.compile(r"^(?:Chapter|Section|Article|Part)\s+[\dIVX]+\b.*$", re.IGNORECASE)
_ARABIC_HEADING = re.compile(r"^(?:الفصل|الباب|المادة|القسم)\s+\S+.*$")
_CONTENTS_LINE = re.compile(r"(?:\.\s?){4,}\s*\d*$")
_LIST_ITEM = re.compile(r"^(?:[-*•▪o]|\(?\d{1,2}[.)]|\(?[a-z][.)])\s+")
_WRAPPED_LINE_CHARS = 50
_SENTENCE_END = (".", "!", "?", "؟", "۔", ":", ";", "؛", "…")


def _check_page_count(count: int, limit: int) -> None:
    if count > limit:
        raise DocumentError(
            "too_many_pages", f"The document has {count} pages; the limit is {limit}."
        )


def _blocks_from_pages(pages: list[str], numbered: bool = True) -> list[Block]:
    page_lines = [clean_text(page).split("\n") for page in pages]
    repeated = _running_headers(page_lines)
    blocks: list[Block] = []
    for number, lines in enumerate(page_lines, start=1):
        kept = [line for line in lines if _line_key(line) not in repeated]
        blocks.extend(_demote_lists(_blocks_from_lines(kept, number if numbered else None)))
    return blocks


def _line_key(line: str) -> str:
    return re.sub(r"\d+", "#", " ".join(line.split()))


def _running_headers(pages: list[list[str]]) -> set[str]:
    """Find page headers and footers: edge lines that repeat on at least half of the pages."""
    if len(pages) < 4:
        return set()
    counts: Counter[str] = Counter()
    for lines in pages:
        filled = [line for line in lines if line.strip()]
        depth = 2 if len(filled) > 8 else 1  # on a short page the second line is body text
        counts.update({_line_key(line) for line in filled[:depth] + filled[-depth:]})
    return {key for key, count in counts.items() if count * 2 >= len(pages)}


def _blocks_from_lines(lines: list[str], page: int | None) -> list[Block]:
    blocks: list[Block] = []
    paragraph: list[str] = []

    def flush() -> None:
        if paragraph:
            blocks.append(Block(" ".join(paragraph), page))
            paragraph.clear()

    lines = [" ".join(line.split()) for line in lines]
    for index, line in enumerate(lines):
        if not line:
            flush()
            continue
        if _CONTENTS_LINE.search(line):  # table of contents entries point elsewhere
            flush()
            continue
        following = lines[index + 1] if index + 1 < len(lines) else ""
        # A line in the middle of a sentence is never a heading, whatever it looks like.
        mid_sentence = bool(paragraph) and not paragraph[-1].endswith(_SENTENCE_END)
        # A long line with text right under it is wrapped prose, such as a numbered step.
        wraps = following[:1].islower() or (bool(following) and len(line) >= _WRAPPED_LINE_CHARS)
        level = 0 if mid_sentence or wraps else heading_level(line)
        if level:
            flush()
            blocks.append(Block(_heading_text(line), page, level))
            continue
        if _LIST_ITEM.match(line):
            flush()
        paragraph.append(line)
    flush()
    return blocks


def _demote_lists(blocks: list[Block]) -> list[Block]:
    """Turn runs of same-level headings with no text between them back into body text.

    "1. Open the lid / 2. Add water / 3. Press start" is a list, not three empty sections.
    """
    levels = [
        block.heading_level if block.heading_level and _NUMBERED_HEADING.match(block.text) else None
        for block in blocks
    ]
    result = list(blocks)
    for index, level in enumerate(levels):
        neighbours = levels[max(index - 1, 0) : index] + levels[index + 1 : index + 2]
        if level and level in neighbours:
            result[index] = Block(blocks[index].text, blocks[index].page)
    return result


def _heading_text(line: str) -> str:
    match = _MARKDOWN_HEADING.match(line)
    return match.group(2) if match else line


def heading_level(line: str) -> int:
    """Guess whether a line of plain text is a heading, and how deep. 0 means it is not."""
    if len(line) > 100 or line.endswith((".", ",", ";", ":", "؛", "،")):
        return 0
    if match := _MARKDOWN_HEADING.match(line):
        return len(match.group(1))
    if _WORD_HEADING.match(line) or _ARABIC_HEADING.match(line):
        return 1
    if match := _NUMBERED_HEADING.match(line):
        number, subnumber, title = match.groups()
        dotted = bool(subnumber) or line.removeprefix("Appendix ")[len(number)] == "."
        if title[0].islower() or re.search(r"[.!?]\s", title):
            return 0
        # "A new policy" and "12 January 2027" are ordinary text; "3 Overview" is a heading.
        if not dotted and (number.isalpha() or re.search(r"\d", title)):
            return 0
        return 1 + subnumber.count(".")
    letters = [c for c in line if c.isalpha()]
    if len(letters) >= 4 and len(line) <= 60 and all(c.isupper() for c in letters):
        # Scripts without upper case never pass isupper(), so this only applies to Latin text.
        return 1
    return 0
