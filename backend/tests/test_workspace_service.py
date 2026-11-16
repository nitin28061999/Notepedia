from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.db.base import Base
from app.db.models import UserProfile, Workspace, WorkspaceMember
from app.services.workspace_service import (
    get_workspace_membership,
    require_workspace_role,
)

pytestmark = pytest.mark.asyncio

@pytest_asyncio.fixture
async def workspace_context():
    """Create an isolated workspace with members of every role."""

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    user_ids = {
        role: uuid4()
        for role in ("owner", "admin", "editor", "viewer", "outsider")
    }
    workspace_id = uuid4()

    async with session_factory() as session:
        session.add_all(
            [
                UserProfile(id=user_id)
                for user_id in user_ids.values()
            ]
        )

        workspace = Workspace(
            id=workspace_id,
            name="Authorization Test Workspace",
            workspace_type="team",
            owner_user_id=user_ids["owner"],
        )
        session.add(workspace)

        session.add_all(
            [
                WorkspaceMember(
                    workspace_id=workspace_id,
                    user_id=user_ids[role],
                    role=role,
                )
                for role in ("owner", "admin", "editor", "viewer")
            ]
        )

        await session.commit()

        yield session, workspace_id, user_ids

    await engine.dispose()


async def test_workspace_member_can_retrieve_membership(workspace_context):
    session, workspace_id, user_ids = workspace_context

    workspace, membership = await get_workspace_membership(
        session,
        workspace_id,
        user_ids["editor"],
    )

    assert workspace.id == workspace_id
    assert membership.user_id == user_ids["editor"]
    assert membership.role == "editor"


async def test_non_member_receives_404(workspace_context):
    session, workspace_id, user_ids = workspace_context

    with pytest.raises(HTTPException) as exc_info:
        await get_workspace_membership(
            session,
            workspace_id,
            user_ids["outsider"],
        )

    assert exc_info.value.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.parametrize(
    ("role", "expected_status"),
    [
        ("viewer", status.HTTP_403_FORBIDDEN),
        ("editor", None),
        ("admin", None),
        ("owner", None),
    ],
)
async def test_editor_permission_level(
    workspace_context,
    role,
    expected_status,
):
    session, workspace_id, user_ids = workspace_context

    if expected_status is not None:
        with pytest.raises(HTTPException) as exc_info:
            await require_workspace_role(
                session,
                workspace_id,
                user_ids[role],
                "editor",
            )

        assert exc_info.value.status_code == expected_status
    else:
        workspace, membership = await require_workspace_role(
            session,
            workspace_id,
            user_ids[role],
            "editor",
        )

        assert workspace.id == workspace_id
        assert membership.role == role


@pytest.mark.parametrize(
    ("role", "expected_status"),
    [
        ("viewer", status.HTTP_403_FORBIDDEN),
        ("editor", status.HTTP_403_FORBIDDEN),
        ("admin", None),
        ("owner", None),
    ],
)
async def test_admin_permission_level(
    workspace_context,
    role,
    expected_status,
):
    session, workspace_id, user_ids = workspace_context

    if expected_status is not None:
        with pytest.raises(HTTPException) as exc_info:
            await require_workspace_role(
                session,
                workspace_id,
                user_ids[role],
                "admin",
            )

        assert exc_info.value.status_code == expected_status
    else:
        _, membership = await require_workspace_role(
            session,
            workspace_id,
            user_ids[role],
            "admin",
        )

        assert membership.role == role


async def test_invalid_minimum_role_raises_value_error(workspace_context):
    session, workspace_id, user_ids = workspace_context

    with pytest.raises(ValueError, match="Invalid minimum workspace role"):
        await require_workspace_role(
            session,
            workspace_id,
            user_ids["owner"],
            "superadmin",
        )
