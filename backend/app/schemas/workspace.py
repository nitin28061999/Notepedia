
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class WorkspaceCreateRequest(BaseModel):
    """Request body for creating a team workspace."""

    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        """Reject workspace names containing only whitespace."""

        value = value.strip()

        if not value:
            raise ValueError("Workspace name cannot be empty.")

        return value

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        # sourcery skip: assign-if-exp, reintroduce-else
        """Normalize an optional workspace description."""

        if value is None:
            return None

        return value.strip() or None


class WorkspaceUpdateRequest(BaseModel):
    """Request body for updating workspace settings."""

    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        """Reject workspace names containing only whitespace."""

        if value is None:
            return None

        value = value.strip()

        if not value:
            raise ValueError("Workspace name cannot be empty.")

        return value

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        # sourcery skip: assign-if-exp, reintroduce-else
        """Normalize an optional workspace description."""

        if value is None:
            return None

        return value.strip() or None

    @model_validator(mode="after")
    def validate_update_fields(self) -> "WorkspaceUpdateRequest":
        """Validate that at least one valid update field is supplied."""

        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")

        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Workspace name cannot be null.")

        return self


class WorkspaceResponse(BaseModel):
    """Public workspace details for an authorized member."""

    id: UUID
    name: str
    description: str | None = None
    workspace_type: str
    created_at: datetime
    role: str
