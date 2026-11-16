
from pathlib import Path

import pymupdf
from docx import Document as DocxDocument

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}


def _extract_pdf_text(file_path: Path) -> str:
    """Extract text from a PDF document."""

    with pymupdf.open(file_path) as document:
        return "\n".join(page.get_text() for page in document) # pyright: ignore[reportCallIssue, reportArgumentType]


def _extract_docx_text(file_path: Path) -> str:
    """Extract paragraphs and table content from a DOCX document."""

    document = DocxDocument(file_path) # pyright: ignore[reportArgumentType]

    text_parts = [
        paragraph.text
        for paragraph in document.paragraphs
        if paragraph.text.strip()
    ]

    for table in document.tables:
        for row in table.rows:
            cells = [
                cell.text.strip()
                for cell in row.cells
                if cell.text.strip()
            ]

            if cells:
                text_parts.append(" | ".join(cells))

    return "\n".join(text_parts)


def _extract_plain_text(file_path: Path) -> str:
    """Read UTF-8 text from TXT or Markdown files."""

    return file_path.read_text(encoding="utf-8-sig")


def extract_document_text(file_path: Path) -> str:
    """Extract readable text from a supported document."""

    extension = file_path.suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported document extension: {extension or 'none'}"
        )

    if not file_path.is_file():
        raise FileNotFoundError("Document file does not exist.")

    try:
        if extension == ".pdf":
            extracted_text = _extract_pdf_text(file_path)
        elif extension == ".docx":
            extracted_text = _extract_docx_text(file_path)
        else:
            extracted_text = _extract_plain_text(file_path)

    except UnicodeDecodeError as exc:
        raise ValueError(
            "Text document must use UTF-8 encoding."
        ) from exc

    cleaned_text = extracted_text.strip()

    if not cleaned_text:
        raise ValueError(
            "Document contains no extractable text."
        )

    return cleaned_text
