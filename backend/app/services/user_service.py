
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import UserProfile, Workspace, WorkspaceMember


def _get_display_name(user_data: dict[str, Any]) -> str | None:
    """Extract a display name from verified Supabase user metadata."""

    metadata = user_data.get("user_metadata") or {}

    if not isinstance(metadata, dict):
        return None

    name = metadata.get("full_name") or metadata.get("name")

    if not isinstance(name, str):
        return None

    name = name.strip()
    return name[:120] or None


def _get_avatar_url(user_data: dict[str, Any]) -> str | None:
    """Extract an avatar URL from Supabase user metadata."""

    metadata = user_data.get("user_metadata") or {}

    if not isinstance(metadata, dict):
        return None

    avatar_url = metadata.get("avatar_url")

    if not isinstance(avatar_url, str):
        return None

    avatar_url = avatar_url.strip()
    return avatar_url[:2048] or None


async def ensure_user_onboarding(
    session: AsyncSession,
    user_data: dict[str, Any],
) -> tuple[UserProfile, Workspace]:
    """Create or retrieve a user's profile and personal workspace."""

    user_id = user_data.get("id")

    if not isinstance(user_id, UUID):
        raise ValueError("A verified UUID is required for onboarding.")

    async with session.begin():
        result = await session.execute(
            select(UserProfile).where(UserProfile.id == user_id)
        )
        user = result.scalar_one_or_none()

        if user is None:
            user = UserProfile(
                id=user_id,
                display_name=_get_display_name(user_data),
                avatar_url=_get_avatar_url(user_data),
            )
            session.add(user)
            await session.flush()

        result = await session.execute(
            select(Workspace).where(
                Workspace.owner_user_id == user_id,
                Workspace.workspace_type == "personal",
            )
        )
        workspace = result.scalar_one_or_none()

        if workspace is None:
            workspace = Workspace(
                name="Personal Workspace",
                workspace_type="personal",
                owner_user_id=user_id,
            )
            session.add(workspace)
            await session.flush()

        result = await session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == user_id,
            )
        )
        membership = result.scalar_one_or_none()

        if membership is None:
            membership = WorkspaceMember(
                workspace_id=workspace.id,
                user_id=user_id,
                role="owner",
            )
            session.add(membership)
        elif membership.role != "owner":
            membership.role = "owner"

    return user, workspace
