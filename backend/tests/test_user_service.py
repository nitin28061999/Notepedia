
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.models import UserProfile, Workspace, WorkspaceMember
from app.services.user_service import ensure_user_onboarding


@pytest_asyncio.fixture
async def db_session():
    """Provide an isolated in-memory SQLite database."""

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
    )

    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest.mark.asyncio
async def test_first_time_onboarding_creates_profile_workspace_and_owner(
    db_session,
):
    user_id = uuid4()

    user_data = {
        "id": user_id,
        "email": "test@example.com",
        "user_metadata": {
            "full_name": "Test User",
            "avatar_url": "https://example.com/avatar.png",
        },
    }

    user, workspace = await ensure_user_onboarding(db_session, user_data)

    assert user.id == user_id
    assert user.display_name == "Test User"
    assert user.avatar_url == "https://example.com/avatar.png"

    assert workspace.owner_user_id == user_id
    assert workspace.workspace_type == "personal"
    assert workspace.name == "Personal Workspace"

    result = await db_session.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == user_id,
        )
    )
    membership = result.scalar_one()

    assert membership.role == "owner"


@pytest.mark.asyncio
async def test_repeat_onboarding_does_not_create_duplicates(db_session):
    user_id = uuid4()

    user_data = {
        "id": user_id,
        "email": "test@example.com",
        "user_metadata": {"name": "Test User"},
    }

    first_user, first_workspace = await ensure_user_onboarding(
        db_session,
        user_data,
    )

    second_user, second_workspace = await ensure_user_onboarding(
        db_session,
        user_data,
    )

    assert second_user.id == first_user.id
    assert second_workspace.id == first_workspace.id

    users = await db_session.execute(select(UserProfile))
    workspaces = await db_session.execute(select(Workspace))
    memberships = await db_session.execute(select(WorkspaceMember))

    assert len(users.scalars().all()) == 1
    assert len(workspaces.scalars().all()) == 1
    assert len(memberships.scalars().all()) == 1


@pytest.mark.asyncio
async def test_onboarding_rejects_non_uuid_user_id(db_session):
    with pytest.raises(ValueError, match="verified UUID"):
        await ensure_user_onboarding(
            db_session,
            {"id": "not-a-uuid", "user_metadata": {}},
        )
