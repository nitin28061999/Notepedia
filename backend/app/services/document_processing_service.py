
from app.services.chunking_service import ChunkingConfig, chunk_text
from app.services.document_extraction_service import extract_document_text
from app.services.storage_service import (
    LocalDocumentStorage,
    get_document_storage,
)


def process_document(
    storage_key: str,
    storage: LocalDocumentStorage | None = None,
    chunking_config: ChunkingConfig | None = None,
) -> list[str]:
    """Extract text from a stored document and split it into chunks."""

    if storage is None:
        storage = get_document_storage()

    file_path = storage.get_file_path(storage_key)

    extracted_text = extract_document_text(file_path)

    chunks = chunk_text(
        extracted_text,
        config=chunking_config,
    )

    if not chunks:
        raise ValueError("Document produced no text chunks.")

    return chunks
