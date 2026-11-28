import sys
from io import BytesIO
from pathlib import Path

import pymupdf
import pytest
from docx import Document as DocxDocument

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.document_extraction_service import extract_document_text


def create_pdf(file_path, text="Notepedia PDF test document"):
    """Create a small PDF fixture."""

    document = pymupdf.open()
    page = document.new_page()

    if text:
        page.insert_text((72, 72), text)

    document.save(file_path)
    document.close()


def create_docx(file_path):
    """Create a DOCX fixture containing paragraphs and a table."""

    document = DocxDocument()
    document.add_paragraph("Notepedia DOCX test document")

    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Document"
    table.cell(0, 1).text = "Extraction"

    document.save(file_path)


def test_extract_pdf_text(tmp_path):
    file_path = tmp_path / "sample.pdf"
    create_pdf(file_path)

    result = extract_document_text(file_path)

    assert "Notepedia PDF test document" in result


def test_extract_docx_text_and_tables(tmp_path):
    file_path = tmp_path / "sample.docx"
    create_docx(file_path)

    result = extract_document_text(file_path)

    assert "Notepedia DOCX test document" in result
    assert "Document | Extraction" in result


def test_extract_txt_text(tmp_path):
    file_path = tmp_path / "sample.txt"
    file_path.write_text(
        "Notepedia plain text document",
        encoding="utf-8",
    )

    result = extract_document_text(file_path)

    assert result == "Notepedia plain text document"


def test_extract_markdown_text(tmp_path):
    file_path = tmp_path / "sample.md"
    file_path.write_text(
        "# Notepedia\n\nMarkdown extraction test",
        encoding="utf-8",
    )

    result = extract_document_text(file_path)

    assert "# Notepedia" in result
    assert "Markdown extraction test" in result


def test_reject_unsupported_extension(tmp_path):
    file_path = tmp_path / "sample.exe"
    file_path.write_text("Unsupported content", encoding="utf-8")

    with pytest.raises(ValueError, match="Unsupported document extension"):
        extract_document_text(file_path)


def test_reject_missing_document(tmp_path):
    file_path = tmp_path / "missing.pdf"

    with pytest.raises(FileNotFoundError):
        extract_document_text(file_path)


def test_reject_empty_txt_document(tmp_path):
    file_path = tmp_path / "empty.txt"
    file_path.write_text("   \n  ", encoding="utf-8")

    with pytest.raises(ValueError, match="no extractable text"):
        extract_document_text(file_path)


def test_reject_empty_pdf_document(tmp_path):
    file_path = tmp_path / "empty.pdf"
    create_pdf(file_path, text="")

    with pytest.raises(ValueError, match="no extractable text"):
        extract_document_text(file_path)


def test_reject_empty_docx_document(tmp_path):
    file_path = tmp_path / "empty.docx"
    DocxDocument().save(file_path)

    with pytest.raises(ValueError, match="no extractable text"):
        extract_document_text(file_path)


def test_reject_invalid_utf8_text(tmp_path):
    file_path = tmp_path / "invalid.txt"
    file_path.write_bytes(b"\xff\xfe\xfa")

    with pytest.raises(ValueError, match="UTF-8 encoding"):
        extract_document_text(file_path)
def test_extract_pdf_from_bytes():
    """Extract PDF text from in-memory bytes."""

    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Notepedia cloud PDF test")

    pdf_bytes = document.tobytes()
    document.close()

    result = extract_document_text(
        pdf_bytes,
        filename="sample.pdf",
    )

    assert "Notepedia cloud PDF test" in result


def test_extract_docx_from_bytes():
    """Extract DOCX text from in-memory bytes."""

    document = DocxDocument()
    document.add_paragraph("Notepedia cloud DOCX test")

    stream = BytesIO()
    document.save(stream)

    result = extract_document_text(
        stream.getvalue(),
        filename="sample.docx",
    )

    assert "Notepedia cloud DOCX test" in result


def test_extract_txt_from_bytes():
    """Extract plain text from in-memory bytes."""

    content = b"Notepedia cloud TXT test"

    result = extract_document_text(
        content,
        filename="sample.txt",
    )

    assert result == "Notepedia cloud TXT test"
