from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.security import get_current_user
from app.db.base import Base
from app.db.models import UserProfile, Workspace, WorkspaceMember
from app.db.session import get_db
from app.main import app


@pytest_asyncio.fixture
async def db_session():
    """Provide an isolated in-memory SQLite database for API tests."""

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


@pytest.fixture
def reset_dependency_overrides():
    """Restore FastAPI dependency overrides after each test."""

    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides.clear()

    yield

    app.dependency_overrides.clear()
    app.dependency_overrides.update(original_overrides)


def override_database(session):
    """Override the production database with an isolated test session."""

    async def get_test_db():
        yield session

    app.dependency_overrides[get_db] = get_test_db


@pytest.mark.asyncio
async def test_auth_me_without_token_returns_401(
    db_session,
    reset_dependency_overrides,
):
    override_database(db_session)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication credentials are missing."


@pytest.mark.asyncio
async def test_auth_me_creates_user_and_personal_workspace(
    db_session,
    reset_dependency_overrides,
):
    user_id = uuid4()

    async def override_current_user():
        return {
            "id": user_id,
            "email": "test@example.com",
            "user_metadata": {
                "full_name": "Test User",
                "avatar_url": "https://example.com/avatar.png",
            },
        }

    app.dependency_overrides[get_current_user] = override_current_user
    override_database(db_session)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/auth/me")

    assert response.status_code == 200

    data = response.json()

    assert data["user"]["id"] == str(user_id)
    assert data["user"]["email"] == "test@example.com"
    assert data["user"]["display_name"] == "Test User"
    assert data["user"]["avatar_url"] == "https://example.com/avatar.png"

    assert data["workspace"]["name"] == "Personal Workspace"
    assert data["workspace"]["workspace_type"] == "personal"
    assert data["workspace"]["role"] == "owner"

    assert "user_metadata" not in data
    assert "access_token" not in data

    users = await db_session.execute(select(UserProfile))
    workspaces = await db_session.execute(select(Workspace))
    memberships = await db_session.execute(select(WorkspaceMember))

    assert len(users.scalars().all()) == 1
    assert len(workspaces.scalars().all()) == 1
    assert len(memberships.scalars().all()) == 1


@pytest.mark.asyncio
async def test_auth_me_repeat_request_returns_same_workspace(
    db_session,
    reset_dependency_overrides,
):
    user_id = uuid4()

    async def override_current_user():
        return {
            "id": user_id,
            "email": "test@example.com",
            "user_metadata": {"name": "Test User"},
        }

    app.dependency_overrides[get_current_user] = override_current_user
    override_database(db_session)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        first_response = await client.get("/api/v1/auth/me")
        second_response = await client.get("/api/v1/auth/me")

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_data = first_response.json()
    second_data = second_response.json()

    assert second_data["user"]["id"] == first_data["user"]["id"]
    assert second_data["workspace"]["id"] == first_data["workspace"]["id"]

    users = await db_session.execute(select(UserProfile))
    workspaces = await db_session.execute(select(Workspace))
    memberships = await db_session.execute(select(WorkspaceMember))

    assert len(users.scalars().all()) == 1
    assert len(workspaces.scalars().all()) == 1
    assert len(memberships.scalars().all()) == 1
