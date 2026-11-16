
import asyncio
import contextlib
from pathlib import Path
from uuid import UUID, uuid4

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


class LocalDocumentStorage:
    """Store uploaded documents safely on the local filesystem."""

    def __init__(self, base_dir: Path, max_size_bytes: int) -> None:
        self.base_dir = base_dir.resolve()
        self.max_size_bytes = max_size_bytes

    def _get_safe_path(self, storage_key: str) -> Path:
        """Resolve a storage key and prevent directory traversal."""

        path = (self.base_dir / storage_key).resolve()

        if not path.is_relative_to(self.base_dir):
            raise ValueError("Invalid storage key.")

        return path

    def get_file_path(self, storage_key: str) -> Path:
        """Return the safe path of an existing stored document."""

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

    def _validate_file_type(self, file: UploadFile) -> None:
        """Validate the uploaded file extension and MIME type."""

        extension = Path(file.filename or "").suffix.lower()
        content_type = (file.content_type or "").split(";", maxsplit=1)[0]
        content_type = content_type.strip().lower()

        allowed_mime_types = ALLOWED_FILE_TYPES.get(extension)

        if not allowed_mime_types or content_type not in allowed_mime_types:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Unsupported file type.",
            )

    async def _validate_file_signature(self, file: UploadFile) -> None:
        """Validate the file content against its declared extension."""

        extension = Path(file.filename or "").suffix.lower()

        if extension == ".pdf":
            signature = await file.read(5)
            await file.seek(0)

            if signature != b"%PDF-":
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail="File content does not match the declared file type.",
                )

    async def save(
        self,
        workspace_id: UUID,
        file: UploadFile,
    ) -> tuple[str, int]: # pyright: ignore[reportReturnType]
        """Save an uploaded file and return its storage key and size."""

        destination: Path | None = None

        try:
            self._validate_file_type(file)

            first_byte = await file.read(1)
            await file.seek(0)

            if not first_byte:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Uploaded document is empty.",
                )

            await self._validate_file_signature(file)

            storage_key = f"{workspace_id}/{uuid4()}"
            destination = self._get_safe_path(storage_key)

            await asyncio.to_thread(
                destination.parent.mkdir,
                parents=True,
                exist_ok=True,
            )

            size_bytes = 0

            with destination.open("xb") as output:
                while chunk := await file.read(1024 * 1024):
                    size_bytes += len(chunk)

                    if size_bytes > self.max_size_bytes:
                        raise HTTPException(
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                            detail="Document exceeds the maximum allowed size.",
                        )

                    await asyncio.to_thread(output.write, chunk)

            if size_bytes == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Uploaded document is empty.",
                )

            return storage_key, size_bytes

        except Exception:
            if destination is not None:
                await asyncio.to_thread(destination.unlink, missing_ok=True)

                with contextlib.suppress(OSError):
                    await asyncio.to_thread(destination.parent.rmdir)

            raise

        finally:
            await file.close()

    async def delete(self, storage_key: str) -> None:
        """Delete a stored document if it exists."""

        try:
            path = self._get_safe_path(storage_key)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid storage key.",
            ) from exc

        await asyncio.to_thread(path.unlink, missing_ok=True)


def get_document_storage() -> LocalDocumentStorage:
    """Build the configured local document storage service."""

    settings = get_settings()

    return LocalDocumentStorage(
        base_dir=settings.document_storage_dir,
        max_size_bytes=settings.max_document_size_bytes,
    )
