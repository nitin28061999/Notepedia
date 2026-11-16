
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.session import get_db
from app.schemas.auth import (
    AuthenticatedUserResponse,
    AuthMeResponse,
    PersonalWorkspaceResponse,
)
from app.services.user_service import ensure_user_onboarding

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.get("/me", response_model=AuthMeResponse)
async def get_me(
    user_data: dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> AuthMeResponse:
    """Return the authenticated user's profile and personal workspace."""

    user, workspace = await ensure_user_onboarding(session, user_data)

    return AuthMeResponse(
        user=AuthenticatedUserResponse(
            id=user.id,
            email=user_data.get("email"),
            display_name=user.display_name,
            avatar_url=user.avatar_url,
        ),
        workspace=PersonalWorkspaceResponse(
            id=workspace.id,
            name=workspace.name,
            description=workspace.description,
            workspace_type=workspace.workspace_type,
            role="owner",
        ),
    )
