import asyncio
import contextlib
from pathlib import Path
from typing import Protocol
from urllib.parse import quote
from uuid import UUID, uuid4

import httpx
from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings

ALLOWED_FILE_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    },
    ".txt": {"text/plain", "application/octet-stream"},
    ".md": {
        "text/markdown",
        "text/plain",
        "application/octet-stream",
    },
}


class DocumentStorage(Protocol):
    """Common interface for document storage backends."""

    async def save(
        self,
        workspace_id: UUID,
        file: UploadFile,
    ) -> tuple[str, int]: ...

    async def read(self, storage_key: str) -> bytes: ...

    async def delete(self, storage_key: str) -> None: ...


class DocumentStorageValidation:
    """Shared upload validation for storage backends."""

    def __init__(self, max_size_bytes: int) -> None:
        self.max_size_bytes = max_size_bytes

    def _validate_file_type(self, file: UploadFile) -> None:
        extension = Path(file.filename or "").suffix.lower()
        content_type = (file.content_type or "").split(";", maxsplit=1)[0]
        content_type = content_type.strip().lower()

        allowed_mime_types = ALLOWED_FILE_TYPES.get(extension)

        if not allowed_mime_types or content_type not in allowed_mime_types:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Unsupported file type.",
            )

    async def _read_upload(self, file: UploadFile) -> bytes:
        """Read and validate an upload without exceeding the size limit."""

        try:
            self._validate_file_type(file)

            extension = Path(file.filename or "").suffix.lower()
            content = bytearray()

            while chunk := await file.read(1024 * 1024):
                content.extend(chunk)

                if len(content) > self.max_size_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        detail="Document exceeds the maximum allowed size.",
                    )

            if not content:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Uploaded document is empty.",
                )

            if extension == ".pdf" and not content.startswith(b"%PDF-"):
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail="File content does not match the declared file type.",
                )

            return bytes(content)

        finally:
            await file.close()


class LocalDocumentStorage(DocumentStorageValidation):
    """Store uploaded documents safely on the local filesystem."""

    def __init__(self, base_dir: Path, max_size_bytes: int) -> None:
        super().__init__(max_size_bytes)
        self.base_dir = base_dir.resolve()

    def _get_safe_path(self, storage_key: str) -> Path:
        path = (self.base_dir / storage_key).resolve()

        if not path.is_relative_to(self.base_dir):
            raise ValueError("Invalid storage key.")

        return path

    def get_file_path(self, storage_key: str) -> Path:
        try:
            path = self._get_safe_path(storage_key)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid storage key.",
            ) from exc

        if not path.is_file():
            raise FileNotFoundError("Stored document file does not exist.")

        return path

    async def save(
        self,
        workspace_id: UUID,
        file: UploadFile,
    ) -> tuple[str, int]:
        destination: Path | None = None

        try:
            content = await self._read_upload(file)

            storage_key = f"{workspace_id}/{uuid4()}"
            destination = self._get_safe_path(storage_key)

            await asyncio.to_thread(
                destination.parent.mkdir,
                parents=True,
                exist_ok=True,
            )

            await asyncio.to_thread(destination.write_bytes, content)

            return storage_key, len(content)

        except Exception:
            if destination is not None:
                await asyncio.to_thread(destination.unlink, missing_ok=True)

                with contextlib.suppress(OSError):
                    await asyncio.to_thread(destination.parent.rmdir)

            raise

    async def read(self, storage_key: str) -> bytes:
        path = self.get_file_path(storage_key)
        return await asyncio.to_thread(path.read_bytes)

    async def delete(self, storage_key: str) -> None:
        try:
            path = self._get_safe_path(storage_key)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid storage key.",
            ) from exc

        await asyncio.to_thread(path.unlink, missing_ok=True)


class SupabaseDocumentStorage(DocumentStorageValidation):
    """Store private documents in Supabase Storage."""

    def __init__(
        self,
        supabase_url: str,
        service_role_key: str,
        bucket: str,
        max_size_bytes: int,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(max_size_bytes)

        if not supabase_url or not service_role_key or not bucket:
            raise RuntimeError(
                "Supabase document storage is missing required configuration."
            )

        self.base_url = supabase_url.rstrip("/")
        self.bucket = bucket
        self.headers = {
            "apikey": service_role_key,
            "Authorization": f"Bearer {service_role_key}",
        }
        self.transport = transport

    def _object_url(self, storage_key: str) -> str:
        """Build a URL only for a valid server-generated object key."""

        parts = storage_key.split("/")

        if len(parts) != 2:
            raise ValueError("Invalid storage key.")

        try:
            UUID(parts[0])
            UUID(parts[1])
        except ValueError as exc:
            raise ValueError("Invalid storage key.") from exc

        bucket = quote(self.bucket, safe="")
        key = "/".join(quote(part, safe="") for part in parts)

        return f"{self.base_url}/storage/v1/object/{bucket}/{key}"

    async def save(
        self,
        workspace_id: UUID,
        file: UploadFile,
    ) -> tuple[str, int]:
        content = await self._read_upload(file)

        storage_key = f"{workspace_id}/{uuid4()}"
        url = self._object_url(storage_key)

        headers = {
            **self.headers,
            "Content-Type": (
                file.content_type or "application/octet-stream"
            ).split(";", maxsplit=1)[0].strip().lower(),
            "x-upsert": "false",
        }

        try:
            async with httpx.AsyncClient(
                timeout=60.0,
                transport=self.transport,
            ) as client:
                response = await client.post(
                    url,
                    headers=headers,
                    content=content,
                )
                response.raise_for_status()

        except httpx.HTTPError as exc:
            raise RuntimeError(
                "Could not upload document to Supabase Storage."
            ) from exc

        return storage_key, len(content)

    async def read(self, storage_key: str) -> bytes:
        try:
            url = self._object_url(storage_key)
        except ValueError as exc:
            raise ValueError("Invalid storage key.") from exc

        try:
            async with httpx.AsyncClient(
                timeout=60.0,
                transport=self.transport,
            ) as client:
                response = await client.get(
                    url,
                    headers=self.headers,
                )

                if response.status_code == 404:
                    raise FileNotFoundError(
                        "Stored document file does not exist."
                    )

                response.raise_for_status()
                return response.content

        except httpx.HTTPError as exc:
            raise RuntimeError(
                "Could not download document from Supabase Storage."
            ) from exc

    async def delete(self, storage_key: str) -> None:
        try:
            url = self._object_url(storage_key)
        except ValueError as exc:
            raise ValueError("Invalid storage key.") from exc

        try:
            async with httpx.AsyncClient(
                timeout=30.0,
                transport=self.transport,
            ) as client:
                response = await client.delete(
                    url,
                    headers=self.headers,
                )
                response.raise_for_status()

        except httpx.HTTPError as exc:
            raise RuntimeError(
                "Could not delete document from Supabase Storage."
            ) from exc


def get_document_storage() -> DocumentStorage:
    """Build the configured document storage backend."""

    settings = get_settings()

    if settings.document_storage_backend == "local":
        return LocalDocumentStorage(
            base_dir=settings.document_storage_dir,
            max_size_bytes=settings.max_document_size_bytes,
        )

    if settings.document_storage_backend == "supabase":
        return SupabaseDocumentStorage(
            supabase_url=settings.supabase_url,
            service_role_key=settings.supabase_service_role_key,
            bucket=settings.supabase_storage_bucket,
            max_size_bytes=settings.max_document_size_bytes,
        )

    raise RuntimeError(
        "Unsupported DOCUMENT_STORAGE_BACKEND configuration."
    )
