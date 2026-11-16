
from uuid import UUID

from pydantic import BaseModel


class AuthenticatedUserResponse(BaseModel):
    """Public information about the authenticated user."""

    id: UUID
    email: str | None = None
    display_name: str | None = None
    avatar_url: str | None = None


class PersonalWorkspaceResponse(BaseModel):
    """The authenticated user's personal workspace."""

    id: UUID
    name: str
    description: str | None = None
    workspace_type: str
    role: str


class AuthMeResponse(BaseModel):
    """Authentication and onboarding response."""

    user: AuthenticatedUserResponse
    workspace: PersonalWorkspaceResponse

