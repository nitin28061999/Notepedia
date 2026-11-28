from io import BytesIO
from pathlib import Path

import pymupdf
from docx import Document as DocxDocument

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}


def _extract_pdf_text(source: Path | BytesIO) -> str:
    """Extract text from a PDF document."""

    if isinstance(source, BytesIO):
        with pymupdf.open(
            stream=source.getvalue(),
            filetype="pdf",
        ) as document:
            return "\n".join(
                page.get_text()
                for page in document
            )

    with pymupdf.open(source) as document:
        return "\n".join(
            page.get_text()
            for page in document
        )


def _extract_docx_text(source: Path | BytesIO) -> str:
    """Extract paragraphs and table content from a DOCX document."""

    document = DocxDocument(source)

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


def _extract_plain_text(source: Path | BytesIO) -> str:
    """Read UTF-8 text from TXT or Markdown files."""

    if isinstance(source, Path):
        return source.read_text(encoding="utf-8-sig")

    return source.read().decode("utf-8-sig")


def extract_document_text(
    source: Path | bytes,
    filename: str | None = None,
) -> str:
    """Extract readable text from a supported document."""

    if isinstance(source, Path):
        extension = (
            Path(filename).suffix.lower()
            if filename
            else source.suffix.lower()
        )
    else:
        extension = Path(filename or "").suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported document extension: {extension or 'none'}"
        )

    if isinstance(source, Path) and not source.is_file():
        raise FileNotFoundError("Document file does not exist.")

    try:
        if isinstance(source, bytes):
            document_source = BytesIO(source)
        else:
            document_source = source

        if extension == ".pdf":
            extracted_text = _extract_pdf_text(document_source)
        elif extension == ".docx":
            extracted_text = _extract_docx_text(document_source)
        else:
            extracted_text = _extract_plain_text(document_source)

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
