
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.session import get_db
from app.schemas.workspace import (
    WorkspaceCreateRequest,
    WorkspaceResponse,
    WorkspaceUpdateRequest,
)
from app.services.workspace_service import (
    create_team_workspace,
    get_workspace_details,
    list_user_workspaces,
    update_workspace,
)

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])

@router.get("", response_model=list[WorkspaceResponse])
async def get_workspaces(
    user_data: dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[WorkspaceResponse]:
    """List workspaces accessible to the authenticated user."""

    workspaces = await list_user_workspaces(
        session=session,
        user_id=user_data["id"],
    )

    return [
        WorkspaceResponse(
            id=workspace.id,
            name=workspace.name,
            description=workspace.description,
            workspace_type=workspace.workspace_type,
            created_at=workspace.created_at,
            role=membership.role,
        )
        for workspace, membership in workspaces
    ]


@router.post(
    "",
    response_model=WorkspaceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_workspace(
    payload: WorkspaceCreateRequest,
    user_data: dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    """Create a team workspace owned by the authenticated user."""

    workspace, membership = await create_team_workspace(
        session=session,
        user_id=user_data["id"],
        name=payload.name,
        description=payload.description,
    )

    return WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        description=workspace.description,
        workspace_type=workspace.workspace_type,
        created_at=workspace.created_at,
        role=membership.role,
    )
@router.get(
    "/{workspace_id}",
    response_model=WorkspaceResponse,
)
async def get_workspace(
    workspace_id: UUID,
    user_data: dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    """Get workspace details for an authorized member."""

    workspace, membership = await get_workspace_details(
        session=session,
        workspace_id=workspace_id,
        user_id=user_data["id"],
    )

    return WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        description=workspace.description,
        workspace_type=workspace.workspace_type,
        created_at=workspace.created_at,
        role=membership.role,
    )


@router.patch(
    "/{workspace_id}",
    response_model=WorkspaceResponse,
)
async def patch_workspace(
    workspace_id: UUID,
    payload: WorkspaceUpdateRequest,
    user_data: dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    """Update workspace settings for an owner or admin."""

    updates = payload.model_dump(exclude_unset=True)

    workspace, membership = await update_workspace(
        session=session,
        workspace_id=workspace_id,
        user_id=user_data["id"],
        updates=updates,
    )

    return WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        description=workspace.description,
        workspace_type=workspace.workspace_type,
        created_at=workspace.created_at,
        role=membership.role,
    )
