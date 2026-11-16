
import pytest

from app.services.chunking_service import ChunkingConfig  # pyright: ignore[reportMissingImports]
from app.services.document_processing_service import process_document  # pyright: ignore[reportMissingImports]
from app.services.storage_service import LocalDocumentStorage  # pyright: ignore[reportMissingImports]


def test_process_document_extracts_and_chunks_text(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)
    storage_key = "workspace-123/sample.txt"

    document_path = tmp_path / storage_key
    document_path.parent.mkdir(parents=True)
    document_path.write_text("abcdefghijklmnopqrstuvwxyz", encoding="utf-8")

    config = ChunkingConfig(chunk_size=10, chunk_overlap=2)

    chunks = process_document(
        storage_key,
        storage=storage,
        chunking_config=config,
    )

    assert chunks == [
        "abcdefghij",
        "ijklmnopqr",
        "qrstuvwxyz",
    ]


def test_process_document_rejects_missing_file(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)

    with pytest.raises(FileNotFoundError):
        process_document(
            "workspace-123/missing.txt",
            storage=storage,
        )


def test_process_document_rejects_unsupported_extension(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)
    storage_key = "workspace-123/sample.exe"

    document_path = tmp_path / storage_key
    document_path.parent.mkdir(parents=True)
    document_path.write_text("Unsupported content", encoding="utf-8")

    with pytest.raises(ValueError, match="Unsupported document extension"):
        process_document(
            storage_key,
            storage=storage,
        )


def test_process_document_rejects_empty_document(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)
    storage_key = "workspace-123/empty.txt"

    document_path = tmp_path / storage_key
    document_path.parent.mkdir(parents=True)
    document_path.write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="no extractable text"):
        process_document(
            storage_key,
            storage=storage,
        )
