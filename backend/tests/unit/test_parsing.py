import io
import zipfile

import pytest

from app.rag.parsing import DocumentError, detect_file_type, heading_level, parse_document
from app.services.sandbox import parse_isolated
from tests.files import FIXTURES, make_docx, make_pdf

LIMITS = {"max_pages": 10, "max_chars": 100_000}


def error_code(call, *args, **kwargs) -> str:
    with pytest.raises(DocumentError) as caught:
        call(*args, **kwargs)
    return caught.value.code


def test_type_comes_from_content():
    assert detect_file_type(make_pdf(["Hello"])) == "pdf"
    assert detect_file_type(make_docx([("Normal", "Hello")])) == "docx"
    assert detect_file_type("مرحبا".encode()) == "txt"
    assert detect_file_type("مرحبا".encode("utf-16")) == "txt"


@pytest.mark.parametrize(
    "data",
    [
        b"\x89PNG\r\n\x1a\n\x00\x00",
        b"MZ\x90\x00\x03\x00",
        b"PK\x03\x04 not really a zip",
        "caf\xe9".encode("latin-1"),
    ],
)
def test_other_content_is_rejected(data):
    assert error_code(detect_file_type, data) == "unsupported_file_type"


def test_zip_that_is_not_word_is_rejected():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", "<x/>")
    assert error_code(detect_file_type, buffer.getvalue()) == "unsupported_file_type"


def test_zip_bomb_is_rejected():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", "<x/>")
        with archive.open("word/media/big", "w", force_zip64=True) as entry:
            for _ in range(201):
                entry.write(bytes(1024 * 1024))
    assert len(buffer.getvalue()) < 1024 * 1024
    assert error_code(detect_file_type, buffer.getvalue()) == "file_too_large"


def test_pdf_keeps_page_numbers():
    parsed = parse_document(
        make_pdf(["First page text here.", "Second page text here."]), "pdf", **LIMITS
    )
    assert parsed.page_count == 2
    assert [(b.page, b.text) for b in parsed.blocks] == [
        (1, "First page text here."),
        (2, "Second page text here."),
    ]


def test_pdf_problems_have_clear_errors():
    assert error_code(parse_document, make_pdf(["", ""]), "pdf", **LIMITS) == "scanned_pdf"
    assert error_code(parse_document, make_pdf(["x"], "pw"), "pdf", **LIMITS) == "encrypted_pdf"
    assert error_code(parse_document, b"%PDF-1.7 broken", "pdf", **LIMITS) == "corrupt_file"
    many = make_pdf(["Some page text that is long enough."] * 11)
    assert error_code(parse_document, many, "pdf", **LIMITS) == "too_many_pages"


def test_arabic_pdf_reading_order():
    """Numbers stay beside the words they belong to, and joined letters are not reversed."""
    data = (FIXTURES / "arabic_policy.pdf").read_bytes()
    parsed = parse_document(data, "pdf", **LIMITS)
    assert [(b.page, b.heading_level, b.text) for b in parsed.blocks] == [
        (1, 0, "سياسة الموارد البشرية"),
        (1, 1, "1. الإجازة السنوية"),
        (
            1,
            0,
            "يحق لكل موظف الحصول على 25 يوم إجازة سنوية مدفوعة الأجر. "
            "يجب تقديم الطلب قبل 14 يومًا على الأقل.",
        ),
        (2, 1, "2. الإجازة المرضية"),
        (
            2,
            0,
            "يجب على الموظف إبلاغ مديره المباشر قبل الساعة 9:00 صباحًا. "
            "تُدفع الإجازة المرضية لمدة 10 أيام.",
        ),
    ]


def test_mixed_direction_pdf():
    data = (FIXTURES / "arabic_mixed.pdf").read_bytes()
    assert [b.text for b in parse_document(data, "pdf", **LIMITS).blocks] == [
        "يلتزم الموظف بمعيار ISO 9001 (الإصدار 2015) في جميع الأقسام.",
        "الراتب بين 3,500 و 4,200 ريال، بنسبة 12.5% سنويًا.",
        "The Arabic term الإجازة السنوية means annual leave.",
    ]


def test_docx_headings_and_tables():
    parsed = parse_document(
        make_docx(
            [("Heading 1", "Leave"), ("Normal", "Ask early."), ("Table", "Type|Days\nAnnual|25")]
        ),
        "docx",
        **LIMITS,
    )
    assert parsed.page_count is None
    assert [(b.heading_level, b.text) for b in parsed.blocks] == [
        (1, "Leave"),
        (0, "Ask early."),
        (0, "Type | Days"),
        (0, "Annual | 25"),
    ]


def test_corrupt_docx():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "not xml")
    assert error_code(parse_document, buffer.getvalue(), "docx", **LIMITS) == "corrupt_file"


def test_text_pages_and_running_headers():
    pages = [f"ACME Manual\n\nBody of page {n} here.\n\nPage {n}" for n in range(1, 5)]
    parsed = parse_document("\f".join(pages).encode(), "txt", **LIMITS)
    assert [(b.page, b.text) for b in parsed.blocks] == [
        (n, f"Body of page {n} here.") for n in range(1, 5)
    ]


def test_text_without_page_breaks_has_no_pages():
    parsed = parse_document(b"Just one paragraph.", "txt", **LIMITS)
    assert parsed.page_count is None
    assert parsed.blocks[0].page is None


def test_empty_and_oversized_text():
    assert error_code(parse_document, b" \n ", "txt", **LIMITS) == "empty_document"
    assert error_code(parse_document, b"a " * 60_000, "txt", **LIMITS) == "document_too_long"


@pytest.mark.parametrize(
    ("line", "level"),
    [
        ("# Overview", 1),
        ("### Details", 3),
        ("4. JWT Claims", 1),
        ('4.1.4. "exp" (Expiration Time) Claim', 3),
        ("3 Overview", 1),
        ("Appendix B. Related Work", 1),
        ("المادة 5 الإجازات", 1),
        ("SAFETY WARNINGS", 1),
        ("30 days of annual leave are given", 0),
        ("12 January 2027", 0),
        ("A new policy applies", 0),
        ("1. Press the button.", 0),
        ("An ordinary line of text", 0),
    ],
)
def test_heading_level(line, level):
    assert heading_level(line) == level


def test_numbered_steps_are_not_headings():
    text = b"SETUP\n\n1. Open the lid\n2. Add water\n3. Press start\n"
    parsed = parse_document(text, "txt", **LIMITS)
    assert [b.heading_level for b in parsed.blocks] == [1, 0, 0, 0]


def test_invisible_characters_are_removed():
    text = "Pay\u200bment\u202e terms\U000e0041 are\u00ad 30 days.".encode()
    assert parse_document(text, "txt", **LIMITS).blocks[0].text == "Payment terms are 30 days."


def test_isolated_parser_returns_results_and_errors():
    options = {**LIMITS, "timeout": 30}
    assert parse_isolated(b"Hello there.", "txt", **options).blocks[0].text == "Hello there."
    assert error_code(parse_isolated, b"  ", "txt", **options) == "empty_document"


def test_isolated_parser_stops_at_the_deadline():
    assert error_code(parse_isolated, b"Hello", "txt", **LIMITS, timeout=0.001) == "parse_timeout"
