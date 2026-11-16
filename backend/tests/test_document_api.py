
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.security import get_current_user
from app.db.base import Base
from app.db.models import Document, UserProfile, Workspace, WorkspaceMember
from app.db.session import get_db
from app.main import app
from app.rag.retrieval.qdrant import get_vector_store
from app.services.storage_service import LocalDocumentStorage, get_document_storage


class FakeVectorStore:
    """Fake Qdrant vector store for document API tests."""

    def __init__(self):
        self.deleted_documents: list[tuple[UUID, UUID]] = []
        self.delete_error: Exception | None = None

    def delete_document_chunks(
        self,
        workspace_id: UUID,
        document_id: UUID,
    ) -> None:
        """Record a document-vector deletion request."""

        if self.delete_error is not None:
            raise self.delete_error

        self.deleted_documents.append((workspace_id, document_id))


@pytest.fixture
def user_data() -> dict:
    """Return a verified test user."""

    return {
        "id": uuid4(),
        "email": "document@example.com",
        "user_metadata": {"full_name": "Document Tester"},
    }


@pytest_asyncio.fixture
async def document_api_client(user_data, tmp_path):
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
                display_name="Document Tester",
            )
        )
        await session.commit()

    async def override_get_db():
        async with test_session_factory() as session:
            yield session

    async def override_get_current_user():
        return user_data

    test_storage = LocalDocumentStorage(
        base_dir=tmp_path / "uploads",
        max_size_bytes=1024,
    )
    test_vector_store = FakeVectorStore()

    async def override_get_document_storage():
        return test_storage

    async def override_get_vector_store():
        return test_vector_store

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_document_storage] = (
        override_get_document_storage
    )
    app.dependency_overrides[get_vector_store] = override_get_vector_store
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        app.state.test_vector_store = test_vector_store
        yield client, test_session_factory, user_data, test_storage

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
            name="Document Test Workspace",
            description="Document API testing",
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


async def create_test_document(
    session_factory,
    workspace_id: UUID,
    user_id: UUID,
) -> UUID:
    """Insert document metadata directly for API tests."""

    async with session_factory() as session:
        document = Document(
            workspace_id=workspace_id,
            uploaded_by_user_id=user_id,
            original_filename="existing.pdf",
            mime_type="application/pdf",
            size_bytes=2048,
            storage_key=f"{workspace_id}/{uuid4()}",
        )
        session.add(document)
        await session.commit()

        return document.id


@pytest.mark.asyncio
async def test_create_document_metadata(document_api_client):
    client, session_factory, user_data, test_storage = document_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )
    file_content = b"%PDF-1.4 test document content"

    response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={
            "file": (
                "notes.pdf",
                file_content,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 201

    data = response.json()
    assert data["workspace_id"] == str(workspace_id)
    assert data["uploaded_by_user_id"] == str(user_data["id"])
    assert data["original_filename"] == "notes.pdf"
    assert data["mime_type"] == "application/pdf"
    assert data["size_bytes"] == len(file_content)
    assert data["processing_status"] == "uploaded"

    async with session_factory() as session:
        document = await session.get(Document, UUID(data["id"]))
        assert document is not None
        assert document.storage_key.startswith(f"{workspace_id}/")


@pytest.mark.asyncio
async def test_create_document_ignores_client_controlled_fields(
    document_api_client,
):
    client, session_factory, user_data, test_storage = document_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={
            "file": (
                "notes.pdf",
                b"%PDF-1.4 test content",
                "application/pdf",
            )
        },
        data={
            "workspace_id": str(uuid4()),
            "uploaded_by_user_id": str(uuid4()),
            "storage_key": "attacker/controlled-key",
            "processing_status": "ready",
        },
    )

    assert response.status_code == 201

    data = response.json()
    assert data["workspace_id"] == str(workspace_id)
    assert data["uploaded_by_user_id"] == str(user_data["id"])
    assert data["processing_status"] == "uploaded"

    async with session_factory() as session:
        document = await session.get(Document, UUID(data["id"]))
        assert document is not None
        assert document.storage_key != "attacker/controlled-key"


@pytest.mark.asyncio
async def test_viewer_cannot_create_document(document_api_client):
    client, session_factory, user_data, test_storage = document_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
        role="viewer",
    )

    response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={
            "file": (
                "notes.pdf",
                b"%PDF-1.4 test content",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_list_workspace_documents(document_api_client):
    client, session_factory, user_data, test_storage = document_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    first_document_id = await create_test_document(
        session_factory,
        workspace_id,
        user_data["id"],
    )
    second_document_id = await create_test_document(
        session_factory,
        workspace_id,
        user_data["id"],
    )

    response = await client.get(
        f"/api/v1/workspaces/{workspace_id}/documents"
    )

    assert response.status_code == 200

    documents = response.json()
    assert len(documents) == 2
    assert {item["id"] for item in documents} == {
        str(first_document_id),
        str(second_document_id),
    }


@pytest.mark.asyncio
async def test_get_workspace_document(document_api_client):
    client, session_factory, user_data, test_storage = document_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    document_id = await create_test_document(
        session_factory,
        workspace_id,
        user_data["id"],
    )

    response = await client.get(
        f"/api/v1/workspaces/{workspace_id}/documents/{document_id}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(document_id)
    assert response.json()["original_filename"] == "existing.pdf"


@pytest.mark.asyncio
async def test_document_cannot_be_accessed_through_another_workspace(
    document_api_client,
):
    client, session_factory, user_data, test_storage = document_api_client

    first_workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )
    second_workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    document_id = await create_test_document(
        session_factory,
        first_workspace_id,
        user_data["id"],
    )

    response = await client.get(
        f"/api/v1/workspaces/{second_workspace_id}/documents/{document_id}"
    )

    assert response.status_code == 404



@pytest.mark.asyncio
async def test_delete_workspace_document(document_api_client):
    client, session_factory, user_data, test_storage = document_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
        role="editor",
    )

    file_content = b"%PDF-1.4 document to delete"

    upload_response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={
            "file": (
                "delete-me.pdf",
                file_content,
                "application/pdf",
            )
        },
    )

    assert upload_response.status_code == 201

    uploaded_document = upload_response.json()
    document_id = UUID(uploaded_document["id"])
    storage_key = None

    async with session_factory() as session:
        document = await session.get(Document, document_id)
        assert document is not None
        storage_key = document.storage_key

    stored_file = test_storage.base_dir / storage_key

    assert stored_file.is_file()
    assert stored_file.read_bytes() == file_content

    response = await client.delete(
        f"/api/v1/workspaces/{workspace_id}/documents/{document_id}"
    )

    assert response.status_code == 204
    assert app.state.test_vector_store.deleted_documents == [
        (workspace_id, document_id)
    ]
    assert not stored_file.exists()

    async with session_factory() as session:
        document = await session.get(Document, document_id)
        assert document is None


@pytest.mark.asyncio
async def test_delete_document_preserves_data_when_qdrant_fails(
    document_api_client,
):
    client, session_factory, user_data, test_storage = document_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
        role="editor",
    )

    file_content = b"%PDF-1.4 document to preserve"

    upload_response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={
            "file": (
                "preserve-me.pdf",
                file_content,
                "application/pdf",
            )
        },
    )

    assert upload_response.status_code == 201

    document_id = UUID(upload_response.json()["id"])

    async with session_factory() as session:
        document = await session.get(Document, document_id)
        assert document is not None
        storage_key = document.storage_key

    stored_file = test_storage.base_dir / storage_key
    assert stored_file.is_file()

    app.state.test_vector_store.delete_error = RuntimeError(
        "Simulated Qdrant deletion failure"
    )

    response = await client.delete(
        f"/api/v1/workspaces/{workspace_id}/documents/{document_id}"
    )

    assert response.status_code == 500

    async with session_factory() as session:
        document = await session.get(Document, document_id)
        assert document is not None

    assert stored_file.is_file()
    assert stored_file.read_bytes() == file_content

    assert app.state.test_vector_store.deleted_documents == []



@pytest.mark.asyncio
async def test_viewer_cannot_delete_document(document_api_client):
    client, session_factory, user_data, test_storage = document_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
        role="viewer",
    )

    document_id = await create_test_document(
        session_factory,
        workspace_id,
        user_data["id"],
    )

    response = await client.delete(
        f"/api/v1/workspaces/{workspace_id}/documents/{document_id}"
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_create_document_rejects_invalid_filename(document_api_client):
    client, session_factory, user_data, test_storage = document_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        files={
            "file": (
                "../private.pdf",
                b"%PDF-1.4 test content",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_document_api_requires_authentication():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get(
            f"/api/v1/workspaces/{uuid4()}/documents"
        )

    assert response.status_code == 401
