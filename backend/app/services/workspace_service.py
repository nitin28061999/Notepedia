from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import UserProfile, Workspace, WorkspaceMember

ROLE_HIERARCHY = {
    "viewer": 1,
    "editor": 2,
    "admin": 3,
    "owner": 4,
}


async def get_workspace_membership(
    session: AsyncSession,
    workspace_id: UUID,
    user_id: UUID,
) -> tuple[Workspace, WorkspaceMember]:
    """Return a workspace and the requesting user's membership."""

    result = await session.execute(
        select(Workspace, WorkspaceMember)
        .join(
            WorkspaceMember,
            WorkspaceMember.workspace_id == Workspace.id,
        )
        .where(
            Workspace.id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )

    membership_data = result.one_or_none()

    if membership_data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found.",
        )

    workspace, membership = membership_data
    return workspace, membership


async def require_workspace_role(
    session: AsyncSession,
    workspace_id: UUID,
    user_id: UUID,
    minimum_role: str,
) -> tuple[Workspace, WorkspaceMember]:
    """Verify workspace membership and minimum required role."""

    if minimum_role not in ROLE_HIERARCHY:
        raise ValueError("Invalid minimum workspace role.")

    workspace, membership = await get_workspace_membership(
        session,
        workspace_id,
        user_id,
    )

    if ROLE_HIERARCHY[membership.role] < ROLE_HIERARCHY[minimum_role]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to perform this action.",
        )

    return workspace, membership


async def create_team_workspace(
    session: AsyncSession,
    user_id: UUID,
    name: str,
    description: str | None = None,
) -> tuple[Workspace, WorkspaceMember]:
    """Create a team workspace and assign its creator as owner."""

    async with session.begin():
        user = await session.get(UserProfile, user_id)

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User profile not found.",
            )

        workspace = Workspace(
            name=name,
            description=description,
            workspace_type="team",
            owner_user_id=user_id,
        )
        session.add(workspace)
        await session.flush()

        membership = WorkspaceMember(
            workspace_id=workspace.id,
            user_id=user_id,
            role="owner",
        )
        session.add(membership)
        await session.flush()

    return workspace, membership


async def list_user_workspaces(
    session: AsyncSession,
    user_id: UUID,
) -> list[tuple[Workspace, WorkspaceMember]]: # pyright: ignore[reportReturnType]
    """List all workspaces the requesting user belongs to."""

    result = await session.execute(
        select(Workspace, WorkspaceMember)
        .join(
            WorkspaceMember,
            WorkspaceMember.workspace_id == Workspace.id,
        )
        .where(WorkspaceMember.user_id == user_id)
        .order_by(Workspace.created_at.desc())
    )

    return list(result.all())


async def get_workspace_details( # pyright: ignore[reportRedeclaration]
    session: AsyncSession,
    workspace_id: UUID,
    user_id: UUID,
) -> tuple[Workspace, WorkspaceMember]:
    """Return workspace details to an existing member."""

    return await get_workspace_membership(
        session,
        workspace_id,
        user_id,
    )


async def update_workspace( # pyright: ignore[reportRedeclaration]
    session: AsyncSession,
    workspace_id: UUID,
    user_id: UUID,
    updates: dict[str, str | None],
) -> tuple[Workspace, WorkspaceMember]: # pyright: ignore[reportReturnType]
    """Update workspace settings for an owner or admin."""

    workspace, membership = await require_workspace_role(
        session,
        workspace_id,
        user_id,
        minimum_role="admin",
    )

    for field, value in updates.items():
        if field not in {"name", "description"}:
            raise ValueError(f"Unsupported workspace field: {field}")

        setattr(workspace, field, value)

    await session.commit()
    await session.refresh(workspace)
    return workspace, membership
