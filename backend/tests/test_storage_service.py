
from io import BytesIO
from uuid import uuid4

import pytest
from fastapi import HTTPException, UploadFile

from app.services.storage_service import LocalDocumentStorage


@pytest.mark.asyncio
async def test_save_document(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)
    workspace_id = uuid4()
    content = b"%PDF-1.7\nNotepedia test document"

    upload = UploadFile(
        file=BytesIO(content),
        filename="sample.pdf",
        headers={"content-type": "application/pdf"},  # pyright: ignore[reportArgumentType]
    )

    storage_key, size_bytes = await storage.save(workspace_id, upload)

    saved_path = tmp_path / storage_key

    assert saved_path.exists()
    assert saved_path.read_bytes() == content
    assert size_bytes == len(content)
    assert storage_key.startswith(str(workspace_id))


@pytest.mark.asyncio
async def test_save_rejects_empty_file(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)

    upload = UploadFile(
        file=BytesIO(b""),
        filename="empty.pdf",
        headers={"content-type": "application/pdf"},  # pyright: ignore[reportArgumentType]
    )

    with pytest.raises(HTTPException) as exc_info:
        await storage.save(uuid4(), upload)

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_save_rejects_oversized_file(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 5)

    upload = UploadFile(
        file=BytesIO(b"%PDF-1.7\n123456"),
        filename="large.pdf",
        headers={"content-type": "application/pdf"},  # pyright: ignore[reportArgumentType]
    )

    with pytest.raises(HTTPException) as exc_info:
        await storage.save(uuid4(), upload)

    assert exc_info.value.status_code == 413
    assert not list(tmp_path.rglob("*"))


@pytest.mark.asyncio
async def test_delete_document(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)
    workspace_id = uuid4()
    content = b"%PDF-1.7\ndocument content"

    upload = UploadFile(
        file=BytesIO(content),
        filename="sample.pdf",
        headers={"content-type": "application/pdf"},  # pyright: ignore[reportArgumentType]
    )

    storage_key, _ = await storage.save(workspace_id, upload)
    saved_path = tmp_path / storage_key

    assert saved_path.exists()

    await storage.delete(storage_key)

    assert not saved_path.exists()


@pytest.mark.asyncio
async def test_delete_rejects_path_traversal(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)

    outside_file = tmp_path.parent / "notepedia-outside-test.txt"
    outside_file.write_text("keep this file")

    try:
        with pytest.raises(HTTPException) as exc_info:
            await storage.delete("../notepedia-outside-test.txt")

        assert exc_info.value.status_code == 400
        assert outside_file.read_text() == "keep this file"
    finally:
        outside_file.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_save_accepts_pdf_file(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)
    content = b"%PDF-1.7\nNotepedia test document"

    upload = UploadFile(
        file=BytesIO(content),
        filename="sample.pdf",
        headers={"content-type": "application/pdf"},  # pyright: ignore[reportArgumentType]
    )

    storage_key, size_bytes = await storage.save(uuid4(), upload)

    assert (tmp_path / storage_key).exists()
    assert size_bytes == len(content)


@pytest.mark.asyncio
async def test_save_rejects_unsupported_file_type(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)

    upload = UploadFile(
        file=BytesIO(b"Executable content"),
        filename="malware.exe",
        headers={"content-type": "application/octet-stream"},  # pyright: ignore[reportArgumentType]
    )

    with pytest.raises(HTTPException) as exc_info:
        await storage.save(uuid4(), upload)

    assert exc_info.value.status_code == 415
    assert not list(tmp_path.iterdir())


@pytest.mark.asyncio
async def test_save_rejects_mismatched_file_type(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)

    upload = UploadFile(
        file=BytesIO(b"Not really a PDF"),
        filename="sample.pdf",
        headers={"content-type": "text/plain"},  # pyright: ignore[reportArgumentType]
    )

    with pytest.raises(HTTPException) as exc_info:
        await storage.save(uuid4(), upload)

    assert exc_info.value.status_code == 415
    assert not list(tmp_path.iterdir())


@pytest.mark.asyncio
async def test_save_rejects_invalid_pdf_signature(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)

    upload = UploadFile(
        file=BytesIO(b"This is not a real PDF"),
        filename="fake.pdf",
        headers={"content-type": "application/pdf"},  # pyright: ignore[reportArgumentType]
    )

    with pytest.raises(HTTPException) as exc_info:
        await storage.save(uuid4(), upload)

    assert exc_info.value.status_code == 415
    assert not list(tmp_path.iterdir())


@pytest.mark.asyncio
async def test_save_accepts_mime_type_with_parameters(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)
    content = b"%PDF-1.7\nNotepedia test document"

    upload = UploadFile(
        file=BytesIO(content),
        filename="sample.pdf",
        headers={"content-type": "application/pdf; charset=utf-8"},  # pyright: ignore[reportArgumentType]
    )

    storage_key, size_bytes = await storage.save(uuid4(), upload)

    assert (tmp_path / storage_key).read_bytes() == content
    assert size_bytes == len(content)


@pytest.mark.asyncio
async def test_save_closes_file_when_validation_fails(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)

    upload = UploadFile(
        file=BytesIO(b"Executable content"),
        filename="malware.exe",
        headers={"content-type": "application/octet-stream"},  # pyright: ignore[reportArgumentType]
    )

    with pytest.raises(HTTPException):
        await storage.save(uuid4(), upload)

    assert upload.file.closed

def test_get_file_path_returns_existing_document(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)
    workspace_id = uuid4()
    storage_key = f"{workspace_id}/sample.pdf"

    document_path = tmp_path / storage_key
    document_path.parent.mkdir(parents=True)
    document_path.write_bytes(b"%PDF-1.7\nTest document")

    result = storage.get_file_path(storage_key)

    assert result == document_path.resolve()
    assert result.is_file()


def test_get_file_path_rejects_path_traversal(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)

    outside_file = tmp_path.parent / "notepedia-outside-test.txt"
    outside_file.write_text("keep this file")

    try:
        with pytest.raises(HTTPException) as exc_info:
            storage.get_file_path("../notepedia-outside-test.txt")

        assert exc_info.value.status_code == 400
        assert outside_file.read_text() == "keep this file"
    finally:
        outside_file.unlink(missing_ok=True)


def test_get_file_path_rejects_missing_document(tmp_path):
    storage = LocalDocumentStorage(tmp_path, 1024)

    with pytest.raises(FileNotFoundError):
        storage.get_file_path(f"{uuid4()}/missing.pdf")
