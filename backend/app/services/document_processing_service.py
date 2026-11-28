import asyncio

from app.services.chunking_service import ChunkingConfig, chunk_text
from app.services.document_extraction_service import extract_document_text
from app.services.storage_service import (
    DocumentStorage,
    LocalDocumentStorage,
    get_document_storage,
)


def _extract_and_chunk(
    content: bytes,
    filename: str,
    chunking_config: ChunkingConfig | None = None,
) -> list[str]:
    """Extract and chunk document content outside the event loop."""

    extracted_text = extract_document_text(
        content,
        filename=filename,
    )

    chunks = chunk_text(
        extracted_text,
        config=chunking_config,
    )

    if not chunks:
        raise ValueError("Document produced no text chunks.")

    return chunks


def process_document(
    storage_key: str,
    storage: DocumentStorage | None = None,
    chunking_config: ChunkingConfig | None = None,
    filename: str | None = None,
) -> list[str]:
    """Extract text from a stored document and split it into chunks."""

    if storage is None:
        storage = get_document_storage()

    if isinstance(storage, LocalDocumentStorage):
        source = storage.get_file_path(storage_key)
        extracted_text = extract_document_text(
            source,
            filename=filename,
        )
    else:
        raise ValueError(
            "Cloud document storage must be processed asynchronously."
        )

    chunks = chunk_text(
        extracted_text,
        config=chunking_config,
    )

    if not chunks:
        raise ValueError("Document produced no text chunks.")

    return chunks


async def process_document_from_storage(
    storage_key: str,
    filename: str,
    storage: DocumentStorage,
    chunking_config: ChunkingConfig | None = None,
) -> list[str]:
    """Download and process a document from any storage backend."""

    if isinstance(storage, LocalDocumentStorage):
        return process_document(
            storage_key,
            storage=storage,
            chunking_config=chunking_config,
            filename=filename,
        )

    content = await storage.read(storage_key)

    return await asyncio.to_thread(
        _extract_and_chunk,
        content,
        filename,
        chunking_config,
    )
