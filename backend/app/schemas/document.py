
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

DocumentStatus = Literal["uploaded", "processing", "ready", "failed"]


class DocumentCreateRequest(BaseModel):
    """Request body for registering document metadata."""

    original_filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=150)
    size_bytes: int = Field(ge=0)

    @field_validator("original_filename")
    @classmethod
    def validate_filename(cls, value: str) -> str:
        """Reject empty filenames and path-containing values."""

        value = value.strip()

        if not value:
            raise ValueError("Filename cannot be empty.")

        if "/" in value or "\\" in value or "\x00" in value:
            raise ValueError("Filename must not contain a file path.")

        return value

    @field_validator("mime_type")
    @classmethod
    def normalize_mime_type(cls, value: str) -> str:
        """Normalize the MIME type."""

        value = value.strip().lower()

        if not value:
            raise ValueError("MIME type cannot be empty.")

        return value


class DocumentResponse(BaseModel):
    """Document metadata returned to authorized workspace members."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    uploaded_by_user_id: UUID
    original_filename: str
    mime_type: str
    size_bytes: int
    processing_status: DocumentStatus
    created_at: datetime
    updated_at: datetime
