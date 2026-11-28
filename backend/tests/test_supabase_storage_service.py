from io import BytesIO
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import HTTPException, UploadFile

from app.services.storage_service import SupabaseDocumentStorage


SUPABASE_URL = "https://example.supabase.co"
TEST_SERVICE_KEY = "test-service-role-key"
BUCKET = "notepedia-documents"


def create_storage(handler):
    transport = httpx.MockTransport(handler)

    return SupabaseDocumentStorage(
        supabase_url=SUPABASE_URL,
        service_role_key=TEST_SERVICE_KEY,
        bucket=BUCKET,
        max_size_bytes=1024,
        transport=transport,
    )


@pytest.mark.asyncio
async def test_supabase_upload_document():
    workspace_id = uuid4()
    content = b"%PDF-1.7\nNotepedia test document"
    captured = {}

    def handler(request):
        captured["request"] = request
        return httpx.Response(200, json={"Key": "uploaded"})

    storage = create_storage(handler)

    upload = UploadFile(
        file=BytesIO(content),
        filename="sample.pdf",
        headers={"content-type": "application/pdf"},
    )

    storage_key, size_bytes = await storage.save(workspace_id, upload)

    request = captured["request"]

    assert request.method == "POST"
    assert request.url.host == "example.supabase.co"
    assert request.url.path.startswith(
        f"/storage/v1/object/{BUCKET}/{workspace_id}/"
    )
    assert request.headers["apikey"] == TEST_SERVICE_KEY
    assert request.headers["authorization"] == (
        f"Bearer {TEST_SERVICE_KEY}"
    )
    assert request.headers["content-type"] == "application/pdf"
    assert request.headers["x-upsert"] == "false"
    assert request.content == content
    assert size_bytes == len(content)

    parts = storage_key.split("/")
    assert parts[0] == str(workspace_id)
    UUID(parts[1])


@pytest.mark.asyncio
async def test_supabase_download_document():
    workspace_id = uuid4()
    object_id = uuid4()
    storage_key = f"{workspace_id}/{object_id}"
    content = b"Notepedia private document content"
    captured = {}

    def handler(request):
        captured["request"] = request
        return httpx.Response(200, content=content)

    storage = create_storage(handler)

    result = await storage.read(storage_key)

    request = captured["request"]

    assert request.method == "GET"
    assert request.url.path == (
        f"/storage/v1/object/{BUCKET}/{storage_key}"
    )
    assert request.headers["apikey"] == TEST_SERVICE_KEY
    assert result == content


@pytest.mark.asyncio
async def test_supabase_delete_document():
    workspace_id = uuid4()
    object_id = uuid4()
    storage_key = f"{workspace_id}/{object_id}"
    captured = {}

    def handler(request):
        captured["request"] = request
        return httpx.Response(200, json={"message": "deleted"})

    storage = create_storage(handler)

    await storage.delete(storage_key)

    request = captured["request"]

    assert request.method == "DELETE"
    assert request.url.path == (
        f"/storage/v1/object/{BUCKET}/{storage_key}"
    )
    assert request.headers["apikey"] == TEST_SERVICE_KEY


@pytest.mark.asyncio
async def test_supabase_download_missing_document():
    storage = create_storage(
        lambda request: httpx.Response(404)
    )

    with pytest.raises(FileNotFoundError):
        await storage.read(f"{uuid4()}/{uuid4()}")


@pytest.mark.asyncio
async def test_supabase_rejects_invalid_storage_key():
    storage = create_storage(
        lambda request: httpx.Response(200)
    )

    with pytest.raises(ValueError, match="Invalid storage key"):
        await storage.read("../outside.txt")

    with pytest.raises(ValueError, match="Invalid storage key"):
        await storage.delete("invalid/key/structure")


@pytest.mark.asyncio
async def test_supabase_upload_rejects_unsupported_file():
    storage = create_storage(
        lambda request: httpx.Response(200)
    )

    upload = UploadFile(
        file=BytesIO(b"Executable content"),
        filename="malware.exe",
        headers={"content-type": "application/octet-stream"},
    )

    with pytest.raises(HTTPException) as exc_info:
        await storage.save(uuid4(), upload)

    assert exc_info.value.status_code == 415
    assert upload.file.closed


@pytest.mark.asyncio
async def test_supabase_upload_handles_http_error():
    storage = create_storage(
        lambda request: httpx.Response(500)
    )

    upload = UploadFile(
        file=BytesIO(b"%PDF-1.7\nTest document"),
        filename="sample.pdf",
        headers={"content-type": "application/pdf"},
    )

    with pytest.raises(
        RuntimeError,
        match="Could not upload document",
    ):
        await storage.save(uuid4(), upload)


@pytest.mark.asyncio
async def test_supabase_delete_handles_http_error():
    storage = create_storage(
        lambda request: httpx.Response(500)
    )

    with pytest.raises(
        RuntimeError,
        match="Could not delete document",
    ):
        await storage.delete(f"{uuid4()}/{uuid4()}")
