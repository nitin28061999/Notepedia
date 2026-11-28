
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.models import Document, UserProfile, Workspace
from app.services import document_ingestion_service
from app.services.document_ingestion_service import ingest_document
from app.services.storage_service import LocalDocumentStorage


@pytest_asyncio.fixture
async def ingestion_test_context(tmp_path):
    """Provide an isolated database and document for ingestion tests."""

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
    )

    user_id = uuid4()

    async with session_factory() as session:
        session.add(
            UserProfile(
                id=user_id,
                display_name="Ingestion Test User",
            )
        )
        await session.commit()

        workspace = Workspace(
            name="Ingestion Test Workspace",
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
            storage_key=f"{workspace.id}/{uuid4()}.txt",
        )
        session.add(document)
        await session.commit()

        document_id = document.id
        workspace_id = workspace.id

    storage = LocalDocumentStorage(
        base_dir=tmp_path / "uploads",
        max_size_bytes=1024,
    )

    yield {
        "session_factory": session_factory,
        "document_id": document_id,
        "workspace_id": workspace_id,
        "user_id": user_id,
        "storage": storage,
    }

    await engine.dispose()


class FakeEmbeddingService:
    """Return deterministic test embeddings."""

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.1] * 768 for _ in texts]


class FakeVectorStore:
    """Capture vector operations without connecting to Qdrant."""

    def __init__(self):
        self.upserted_chunks = []
        self.deleted_documents = []

    def upsert_chunks(
        self,
        workspace_id,
        document_id,
        chunks,
        embeddings,
        uploaded_by_user_id,
    ):
        self.upserted_chunks = list(chunks)

    def delete_document_chunks(
        self,
        workspace_id,
        document_id,
    ):
        self.deleted_documents.append(
            (workspace_id, document_id)
        )


class FailingEmbeddingService:
    """Simulate a Gemini embedding failure."""

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("Embedding service unavailable.")


class FailingVectorStore(FakeVectorStore):
    """Simulate a Qdrant upsert failure."""

    def upsert_chunks(
        self,
        workspace_id,
        document_id,
        chunks,
        embeddings,
        uploaded_by_user_id,
    ):
        raise RuntimeError("Vector database unavailable.")


@pytest.fixture
def mock_document_processing(monkeypatch):
    """Replace extraction and chunking with predictable chunks."""

    def fake_process_document(
        storage_key,
        storage,
        filename=None,
    ):
        return [
            "First document chunk.",
            "Second document chunk.",
        ]

    monkeypatch.setattr(
        document_ingestion_service,
        "process_document",
        fake_process_document,
    )


async def get_document_status(session_factory, document_id):
    async with session_factory() as session:
        result = await session.execute(
            select(Document).where(Document.id == document_id)
        )
        document = result.scalar_one_or_none()

        return (
            document.processing_status
            if document is not None
            else None
        )


@pytest.mark.asyncio
async def test_ingest_document_success(
    ingestion_test_context,
    mock_document_processing,
):
    context = ingestion_test_context
    vector_store = FakeVectorStore()

    async with context["session_factory"]() as session:
        result = await ingest_document(
            session=session,
            document_id=context["document_id"],
            storage=context["storage"],
            embedding_service=FakeEmbeddingService(), # pyright: ignore[reportArgumentType]
            vector_store=vector_store, # pyright: ignore[reportArgumentType]
        )

    assert result is True

    assert await get_document_status(
        context["session_factory"],
        context["document_id"],
    ) == "ready"

    assert vector_store.upserted_chunks == [
        "First document chunk.",
        "Second document chunk.",
    ]


@pytest.mark.asyncio
async def test_ingest_document_cannot_claim_twice(
    ingestion_test_context,
    mock_document_processing,
):
    context = ingestion_test_context
    vector_store = FakeVectorStore()

    async with context["session_factory"]() as session:
        first_result = await ingest_document(
            session=session,
            document_id=context["document_id"],
            storage=context["storage"],
            embedding_service=FakeEmbeddingService(), # pyright: ignore[reportArgumentType]
            vector_store=vector_store, # pyright: ignore[reportArgumentType]
        )

        second_result = await ingest_document(
            session=session,
            document_id=context["document_id"],
            storage=context["storage"],
            embedding_service=FakeEmbeddingService(), # pyright: ignore[reportArgumentType]
            vector_store=vector_store, # pyright: ignore[reportArgumentType]
        )

    assert first_result is True
    assert second_result is False
    assert len(vector_store.upserted_chunks) == 2


@pytest.mark.asyncio
async def test_ingest_document_marks_failed_on_embedding_error(
    ingestion_test_context,
    mock_document_processing,
):
    context = ingestion_test_context
    vector_store = FakeVectorStore()

    async with context["session_factory"]() as session:
        with pytest.raises(
            RuntimeError,
            match="Embedding service unavailable",
        ):
            await ingest_document(
                session=session,
                document_id=context["document_id"],
                storage=context["storage"],
                embedding_service=FailingEmbeddingService(), # pyright: ignore[reportArgumentType]
                vector_store=vector_store, # pyright: ignore[reportArgumentType]
            )

    assert await get_document_status(
        context["session_factory"],
        context["document_id"],
    ) == "failed"

    assert vector_store.upserted_chunks == []
    assert vector_store.deleted_documents == [
        (context["workspace_id"], context["document_id"])
    ]


@pytest.mark.asyncio
async def test_ingest_document_marks_failed_on_qdrant_error(
    ingestion_test_context,
    mock_document_processing,
):
    context = ingestion_test_context
    vector_store = FailingVectorStore()

    async with context["session_factory"]() as session:
        with pytest.raises(
            RuntimeError,
            match="Vector database unavailable",
        ):
            await ingest_document(
                session=session,
                document_id=context["document_id"],
                storage=context["storage"],
                embedding_service=FakeEmbeddingService(), # pyright: ignore[reportArgumentType]
                vector_store=vector_store, # pyright: ignore[reportArgumentType]
            )

    assert await get_document_status(
        context["session_factory"],
        context["document_id"],
    ) == "failed"

    assert vector_store.deleted_documents == [
        (context["workspace_id"], context["document_id"])
    ]


@pytest.mark.asyncio
async def test_ingest_nonexistent_document_returns_false(
    ingestion_test_context,
):
    context = ingestion_test_context

    async with context["session_factory"]() as session:
        result = await ingest_document(
            session=session,
            document_id=uuid4(),
            storage=context["storage"],
            embedding_service=FakeEmbeddingService(), # pyright: ignore[reportArgumentType]
            vector_store=FakeVectorStore(), # pyright: ignore[reportArgumentType]
        )

    assert result is False
