from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from app.core.security import get_current_user
from app.db.base import Base
from app.db.models import UserProfile, Workspace, WorkspaceMember
from app.db.session import get_db
from app.main import app


@pytest.fixture
def user_data() -> dict:
    """Return a verified test user."""

    return {
        "id": uuid4(),
        "email": "workspace@example.com",
        "user_metadata": {"full_name": "Workspace Tester"},
    }


@pytest_asyncio.fixture
async def workspace_api_client(user_data):
    """Provide an isolated database and authenticated API client."""

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    test_session_factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
    )

    async with test_session_factory() as session:
        session.add(
            UserProfile(
                id=user_data["id"],
                display_name="Workspace Tester",
            )
        )
        await session.commit()

    async def override_get_db():
        async with test_session_factory() as session:
            yield session

    async def override_get_current_user():
        return user_data

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client, test_session_factory, user_data

    app.dependency_overrides.clear()
    await engine.dispose()


async def create_test_workspace(
    session_factory,
    owner_id: UUID,
    role: str = "owner",
) -> UUID:
    """Create a workspace and membership for API tests."""
    async with session_factory() as session:
        workspace = Workspace(
            name="Test Workspace",
            description="Initial description",
            workspace_type="team",
            owner_user_id=owner_id,
        )
        session.add(workspace)
        await session.flush()

        session.add(
            WorkspaceMember(
                workspace_id=workspace.id,
                user_id=owner_id,
                role=role,
            )
        )
        await session.commit()

        return workspace.id


@pytest.mark.asyncio
async def test_create_team_workspace(workspace_api_client):
    client, session_factory, user_data = workspace_api_client

    response = await client.post(
        "/api/v1/workspaces",
        json={
            "name": "Engineering Team",
            "description": "Engineering collaboration",
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["name"] == "Engineering Team"
    assert data["workspace_type"] == "team"
    assert data["role"] == "owner"

    async with session_factory() as session:
        result = await session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == UUID(data["id"]),
                WorkspaceMember.user_id == user_data["id"],
            )
        )
        membership = result.scalar_one()

        assert membership.role == "owner"


@pytest.mark.asyncio
async def test_list_user_workspaces(workspace_api_client):
    client, session_factory, user_data = workspace_api_client

    async with session_factory() as session:
        personal_workspace = Workspace(
            name="Personal Workspace",
            workspace_type="personal",
            owner_user_id=user_data["id"],
        )
        session.add(personal_workspace)
        await session.flush()

        session.add(
            WorkspaceMember(
                workspace_id=personal_workspace.id,
                user_id=user_data["id"],
                role="owner",
            )
        )
        await session.commit()

    response = await client.get("/api/v1/workspaces")

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["name"] == "Personal Workspace"
    assert data[0]["role"] == "owner"


@pytest.mark.asyncio
async def test_list_workspaces_excludes_other_users(workspace_api_client):
    client, session_factory, user_data = workspace_api_client

    other_user_id = uuid4()

    async with session_factory() as session:
        session.add(
            UserProfile(
                id=other_user_id,
                display_name="Another User",
            )
        )
        await session.flush()

        other_workspace = Workspace(
            name="Private Workspace",
            workspace_type="personal",
            owner_user_id=other_user_id,
        )
        session.add(other_workspace)
        await session.flush()

        session.add(
            WorkspaceMember(
                workspace_id=other_workspace.id,
                user_id=other_user_id,
                role="owner",
            )
        )
        await session.commit()

    response = await client.get("/api/v1/workspaces")

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_create_workspace_rejects_blank_name(workspace_api_client):
    client, _, _ = workspace_api_client

    response = await client.post(
        "/api/v1/workspaces",
        json={"name": "   "},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_workspace_creation_ignores_client_owner_and_role(
    workspace_api_client,
):
    client, _, user_data = workspace_api_client

    response = await client.post(
        "/api/v1/workspaces",
        json={
            "name": "Secure Workspace",
            "owner_user_id": str(uuid4()),
            "role": "admin",
        },
    )

    assert response.status_code == 201
    assert response.json()["role"] == "owner"
    assert response.json()["id"]


@pytest.mark.asyncio
async def test_workspace_api_requires_authentication():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/workspaces")

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_workspace_details(workspace_api_client):
    client, session_factory, user_data = workspace_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    response = await client.get(
        f"/api/v1/workspaces/{workspace_id}"
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Test Workspace"
    assert response.json()["role"] == "owner"


@pytest.mark.asyncio
async def test_get_workspace_rejects_non_member(workspace_api_client):
    client, session_factory, _ = workspace_api_client

    other_user_id = uuid4()

    async with session_factory() as session:
        session.add(
            UserProfile(
                id=other_user_id,
                display_name="Other User",
            )
        )
        await session.commit()

    workspace_id = await create_test_workspace(
        session_factory,
        other_user_id,
    )

    response = await client.get(
        f"/api/v1/workspaces/{workspace_id}"
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_owner_can_update_workspace(workspace_api_client):
    client, session_factory, user_data = workspace_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    response = await client.patch(
        f"/api/v1/workspaces/{workspace_id}",
        json={
            "name": "Updated Workspace",
            "description": "Updated description",
        },
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Workspace"
    assert response.json()["description"] == "Updated description"
    assert response.json()["role"] == "owner"


@pytest.mark.asyncio
async def test_admin_can_update_workspace(workspace_api_client):
    client, session_factory, user_data = workspace_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
        role="admin",
    )

    response = await client.patch(
        f"/api/v1/workspaces/{workspace_id}",
        json={"name": "Admin Updated Workspace"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Admin Updated Workspace"
    assert response.json()["role"] == "admin"


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["editor", "viewer"])
async def test_editor_and_viewer_cannot_update_workspace(
    workspace_api_client,
    role,
):
    client, session_factory, user_data = workspace_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
        role=role,
    )

    response = await client.patch(
        f"/api/v1/workspaces/{workspace_id}",
        json={"name": "Unauthorized Update"},
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_patch_workspace_rejects_empty_payload(workspace_api_client):
    client, session_factory, user_data = workspace_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    response = await client.patch(
        f"/api/v1/workspaces/{workspace_id}",
        json={},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_patch_workspace_rejects_null_name(workspace_api_client):
    client, session_factory, user_data = workspace_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    response = await client.patch(
        f"/api/v1/workspaces/{workspace_id}",
        json={"name": None},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_patch_workspace_can_clear_description(workspace_api_client):
    client, session_factory, user_data = workspace_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    response = await client.patch(
        f"/api/v1/workspaces/{workspace_id}",
        json={"description": None},
    )

    assert response.status_code == 200
    assert response.json()["description"] is None


@pytest.mark.asyncio
async def test_patch_workspace_rejects_non_member(workspace_api_client):
    client, session_factory, _ = workspace_api_client

    other_user_id = uuid4()

    async with session_factory() as session:
        session.add(
            UserProfile(
                id=other_user_id,
                display_name="Other User",
            )
        )
        await session.commit()

    workspace_id = await create_test_workspace(
        session_factory,
        other_user_id,
    )

    response = await client.patch(
        f"/api/v1/workspaces/{workspace_id}",
        json={"name": "Unauthorized"},
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_patch_workspace_rejects_unknown_workspace(workspace_api_client):
    client, _, _ = workspace_api_client

    response = await client.patch(
        f"/api/v1/workspaces/{uuid4()}",
        json={"name": "Updated"},
    )

    assert response.status_code == 404
