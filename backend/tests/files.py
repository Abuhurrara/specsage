"""Build small documents in memory for tests."""

import io
from pathlib import Path

import docx
from fpdf import FPDF

FIXTURES = Path(__file__).parent / "fixtures"


def make_pdf(pages: list[str], password: str | None = None) -> bytes:
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    if password:
        pdf.set_encryption(owner_password="owner", user_password=password)
    for text in pages:
        pdf.add_page()
        for paragraph in text.split("\n\n"):
            if paragraph:
                pdf.multi_cell(0, 6, paragraph, new_x="LMARGIN", new_y="NEXT")
                pdf.ln(6)
    return bytes(pdf.output())


def make_docx(items: list[tuple[str, str]]) -> bytes:
    """Items are (style, text) pairs, for example ("Heading 1", "Leave")."""
    document = docx.Document()
    for style, text in items:
        if style == "Table":
            table = document.add_table(rows=0, cols=2)
            for row in text.split("\n"):
                for cell, value in zip(table.add_row().cells, row.split("|"), strict=True):
                    cell.text = value
        else:
            document.add_paragraph(text, style=style)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
