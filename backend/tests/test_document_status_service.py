
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.models import Document, UserProfile, Workspace
from app.services.document_service import claim_document_for_processing


@pytest_asyncio.fixture
async def test_session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    yield async_sessionmaker(
        engine,
        expire_on_commit=False,
    )
    await engine.dispose()


async def create_test_document(session):
    user_id = uuid4()

    user = UserProfile(
        id=user_id,
        display_name="Status Test User",
    )
    session.add(user)
    await session.commit()

    workspace = Workspace(
        name="Status Test Workspace",
        workspace_type="team",
        owner_user_id=user_id,
    )
    session.add(workspace)
    await session.commit()

    document = Document(
        workspace_id=workspace.id,
        uploaded_by_user_id=user_id,
        original_filename="test.txt",
        mime_type="text/plain",
        size_bytes=100,
        storage_key=f"{uuid4()}.txt",
    )
    session.add(document)
    await session.commit()

    return document.id


@pytest.mark.asyncio
async def test_claim_uploaded_document(test_session_factory):
    async with test_session_factory() as session:
        document_id = await create_test_document(session)

        claimed = await claim_document_for_processing(
            session,
            document_id,
        ) # pyright: ignore[reportCallIssue]

        assert claimed is True

        result = await session.execute(
            select(Document).where(Document.id == document_id)
        )
        document = result.scalar_one()

        assert document.processing_status == "processing"


@pytest.mark.asyncio
async def test_cannot_claim_document_twice(test_session_factory):
    async with test_session_factory() as session:
        document_id = await create_test_document(session)

        first_claim = await claim_document_for_processing(
            session,
            document_id,
        ) # pyright: ignore[reportCallIssue]
        second_claim = await claim_document_for_processing(
            session,
            document_id,
        ) # pyright: ignore[reportCallIssue]

        assert first_claim is True
        assert second_claim is False


@pytest.mark.asyncio
async def test_claim_nonexistent_document_returns_false(
    test_session_factory,
):
    async with test_session_factory() as session:
        claimed = await claim_document_for_processing(
            session,
            uuid4(),
        ) # pyright: ignore[reportCallIssue]

        assert claimed is False
