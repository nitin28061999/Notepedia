
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.v1.chat import get_retrieval_service
from app.core.security import get_current_user
from app.db.base import Base
from app.db.models import (
    Document,
    UserProfile,
    Workspace,
    WorkspaceMember,
)
from app.db.session import get_db
from app.main import app
from app.rag.retrieval.qdrant import get_vector_store
from app.rag.retrieval.service import RAGRetrievalService


class FakeEmbeddingService:
    """Provide deterministic query embeddings for API tests."""

    def embed_query(self, query: str) -> list[float]:
        return [0.1] * 768


class FakeVectorStore:
    """Provide controlled Qdrant search results."""

    def __init__(self):
        self.points = []

    def search(
        self,
        workspace_id: UUID,
        query_vector: list[float],
        limit: int = 5,
        document_id: UUID | None = None,
    ):
        results = self.points

        if document_id is not None:
            results = [
                point
                for point in results
                if point.payload["document_id"] == str(document_id)
            ]

        return results[:limit]


class FakeGenerationService:
    """Record generation calls and return a predictable answer."""

    def __init__(self):
        self.calls = []
        self.error = None

    def generate_answer(self, question: str, context: str) -> str:
        self.calls.append((question, context))

        if self.error is not None:
            raise self.error

        return "The document explains the requested topic."


@pytest.fixture
def user_data() -> dict:
    """Return an authenticated test user."""

    return {
        "id": uuid4(),
        "email": "chat@example.com",
        "user_metadata": {"full_name": "Chat Tester"},
    }


@pytest_asyncio.fixture
async def chat_api_client(user_data, monkeypatch):
    """Provide an isolated database and fake AI services."""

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
                display_name="Chat Tester",
            )
        )
        await session.commit()

    async def override_get_db():
        async with test_session_factory() as session:
            yield session

    async def override_get_current_user():
        return user_data

    fake_vector_store = FakeVectorStore()
    fake_generation_service = FakeGenerationService()

    fake_retrieval_service = RAGRetrievalService(
        embedding_service=FakeEmbeddingService() # pyright: ignore[reportArgumentType]
    )

    def override_get_vector_store():
        return fake_vector_store

    def override_get_retrieval_service():
        return fake_retrieval_service

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = (
        override_get_current_user
    )
    app.dependency_overrides[get_vector_store] = (
        override_get_vector_store
    )
    app.dependency_overrides[get_retrieval_service] = (
        override_get_retrieval_service
    )
    monkeypatch.setattr(
        "app.api.v1.chat.get_generation_service",
        lambda: fake_generation_service,
    )

    async with AsyncClient(
        transport=ASGITransport(
            app=app,
            raise_app_exceptions=False,
        ),
        base_url="http://test",
    ) as client:
        yield (
            client,
            test_session_factory,
            user_data,
            fake_vector_store,
            fake_generation_service,
        )

    app.dependency_overrides.clear()
    await engine.dispose()


async def create_test_workspace(
    session_factory,
    owner_id: UUID,
    role: str = "owner",
) -> UUID:
    """Create a workspace and membership."""

    async with session_factory() as session:
        workspace = Workspace(
            name="Chat Test Workspace",
            description="Chat API testing",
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


async def create_ready_document(
    session_factory,
    workspace_id: UUID,
    user_id: UUID,
    filename: str = "knowledge.pdf",
) -> UUID:
    """Insert a document that is ready for retrieval."""

    async with session_factory() as session:
        document = Document(
            workspace_id=workspace_id,
            uploaded_by_user_id=user_id,
            original_filename=filename,
            mime_type="application/pdf",
            size_bytes=2048,
            storage_key=f"{workspace_id}/{uuid4()}",
            processing_status="ready",
        )
        session.add(document)
        await session.commit()

        return document.id


def make_point(
    workspace_id: UUID,
    document_id: UUID,
    text: str = "Notepedia uses retrieval augmented generation.",
    chunk_index: int = 0,
    score: float = 0.95,
):
    """Create a Qdrant-like scored point."""

    return SimpleNamespace(
        payload={
            "workspace_id": str(workspace_id),
            "document_id": str(document_id),
            "chunk_index": chunk_index,
            "text": text,
        },
        score=score,
    )


@pytest.mark.asyncio
async def test_chat_returns_answer_and_sources(chat_api_client):
    (
        client,
        session_factory,
        user_data,
        vector_store,
        generation_service,
    ) = chat_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    document_id = await create_ready_document(
        session_factory,
        workspace_id,
        user_data["id"],
        filename="architecture.pdf",
    )

    vector_store.points = [
        make_point(
            workspace_id,
            document_id,
            text="Notepedia uses retrieval augmented generation.",
            chunk_index=2,
        )
    ]

    response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/chat",
        json={
            "question": "How does Notepedia work?",
            "top_k": 5,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["answer"] == (
        "The document explains the requested topic."
    )
    assert len(data["sources"]) == 1
    assert data["sources"][0]["document_id"] == str(document_id)
    assert data["sources"][0]["filename"] == "architecture.pdf"
    assert data["sources"][0]["chunk_number"] == 3

    assert len(generation_service.calls) == 1
    assert "retrieval augmented generation" in (
        generation_service.calls[0][1]
    )


@pytest.mark.asyncio
async def test_chat_returns_fallback_without_context(chat_api_client):
    (
        client,
        session_factory,
        user_data,
        vector_store,
        generation_service,
    ) = chat_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    await create_ready_document(
        session_factory,
        workspace_id,
        user_data["id"],
    )

    vector_store.points = []

    response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/chat",
        json={"question": "What is in the document?"},
    )

    assert response.status_code == 200
    assert "couldn't find relevant information" in (
        response.json()["answer"]
    ).lower()
    assert response.json()["sources"] == []
    assert generation_service.calls == []


@pytest.mark.asyncio
async def test_chat_rejects_unavailable_selected_document(
    chat_api_client,
):
    (
        client,
        session_factory,
        user_data,
        vector_store,
        generation_service,
    ) = chat_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    await create_ready_document(
        session_factory,
        workspace_id,
        user_data["id"],
    )

    response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/chat",
        json={
            "question": "Explain this document.",
            "document_ids": [str(uuid4())],
        },
    )

    assert response.status_code == 404
    assert generation_service.calls == []


@pytest.mark.asyncio
async def test_chat_rejects_non_member(chat_api_client):
    (
        client,
        session_factory,
        user_data,
        vector_store,
        generation_service,
    ) = chat_api_client

    other_user_id = uuid4()

    async with session_factory() as session:
        session.add(
            UserProfile(
                id=other_user_id,
                display_name="Another User",
            )
        )
        await session.commit()

    workspace_id = await create_test_workspace(
        session_factory,
        other_user_id,
    )

    response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/chat",
        json={"question": "Private workspace question?"},
    )

    assert response.status_code == 404
    assert generation_service.calls == []


@pytest.mark.asyncio
async def test_chat_handles_generation_failure(chat_api_client):
    (
        client,
        session_factory,
        user_data,
        vector_store,
        generation_service,
    ) = chat_api_client

    workspace_id = await create_test_workspace(
        session_factory,
        user_data["id"],
    )

    document_id = await create_ready_document(
        session_factory,
        workspace_id,
        user_data["id"],
    )

    vector_store.points = [
        make_point(workspace_id, document_id)
    ]

    generation_service.error = RuntimeError(
        "Simulated Gemini failure"
    )

    response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/chat",
        json={"question": "Explain the document."},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Unable to generate an answer at this time."
    )
    assert len(generation_service.calls) == 1


@pytest.mark.asyncio
async def test_chat_requires_authentication(chat_api_client):
    client, _, _, _, _ = chat_api_client

    app.dependency_overrides.pop(get_current_user)

    response = await client.post(
        f"/api/v1/workspaces/{uuid4()}/chat",
        json={"question": "Question?"},
    )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_chat_rejects_blank_question(chat_api_client):
    client, _, _, _, generation_service = chat_api_client

    response = await client.post(
        f"/api/v1/workspaces/{uuid4()}/chat",
        json={"question": "   "},
    )

    assert response.status_code == 422
    assert generation_service.calls == []
