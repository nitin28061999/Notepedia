
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient

from app.rag.retrieval.qdrant import QdrantVectorStore


@pytest.fixture
def vector_store():
    client = QdrantClient(":memory:")
    store = QdrantVectorStore(client=client)

    yield store

    store.close()


def make_vector(value: float = 0.1) -> list[float]:
    return [value] * QdrantVectorStore.VECTOR_DIMENSIONS


def test_collection_is_created(vector_store):
    vector_store.ensure_collection()

    assert vector_store.client.collection_exists(
        vector_store.COLLECTION_NAME
    )


def test_upsert_and_search_chunks(vector_store):
    workspace_id = uuid4()
    document_id = uuid4()

    chunks = [
        "Notepedia is a knowledge management platform.",
        "It uses retrieval augmented generation.",
    ]
    embeddings = [
        make_vector(0.1),
        make_vector(0.2),
    ]

    vector_store.upsert_chunks(
        workspace_id=workspace_id,
        document_id=document_id,
        chunks=chunks,
        embeddings=embeddings,
        uploaded_by_user_id=uuid4(),
    )

    results = vector_store.search(
        workspace_id=workspace_id,
        query_vector=make_vector(0.1),
        limit=5,
    )

    assert len(results) == 2
    assert all(result.payload is not None for result in results)

    returned_texts = {
        result.payload["text"]
        for result in results
        if result.payload is not None
    }

    assert returned_texts == set(chunks)


def test_search_isolated_by_workspace(vector_store):
    workspace_one = uuid4()
    workspace_two = uuid4()
    document_id = uuid4()

    vector_store.upsert_chunks(
        workspace_id=workspace_one,
        document_id=document_id,
        chunks=["Private workspace one content."],
        embeddings=[make_vector(0.1)],
        uploaded_by_user_id=uuid4(),
    )

    vector_store.upsert_chunks(
        workspace_id=workspace_two,
        document_id=uuid4(),
        chunks=["Private workspace two content."],
        embeddings=[make_vector(0.2)],
        uploaded_by_user_id=uuid4(),
    )

    results = vector_store.search(
        workspace_id=workspace_one,
        query_vector=make_vector(0.1),
    )

    assert len(results) == 1
    assert results[0].payload["text"] == (
        "Private workspace one content."
    )


def test_search_can_filter_by_document(vector_store):
    workspace_id = uuid4()
    document_one = uuid4()
    document_two = uuid4()

    vector_store.upsert_chunks(
        workspace_id=workspace_id,
        document_id=document_one,
        chunks=["First document content."],
        embeddings=[make_vector(0.1)],
        uploaded_by_user_id=uuid4(),
    )

    vector_store.upsert_chunks(
        workspace_id=workspace_id,
        document_id=document_two,
        chunks=["Second document content."],
        embeddings=[make_vector(0.2)],
        uploaded_by_user_id=uuid4(),
    )

    results = vector_store.search(
        workspace_id=workspace_id,
        query_vector=make_vector(0.1),
        document_id=document_one,
    )

    assert len(results) == 1
    assert results[0].payload["document_id"] == str(document_one)


def test_upsert_is_idempotent(vector_store):
    workspace_id = uuid4()
    document_id = uuid4()
    user_id = uuid4()

    for _ in range(2):
        vector_store.upsert_chunks(
            workspace_id=workspace_id,
            document_id=document_id,
            chunks=["Repeated content."],
            embeddings=[make_vector()],
            uploaded_by_user_id=user_id,
        )

    results = vector_store.search(
        workspace_id=workspace_id,
        query_vector=make_vector(),
    )

    assert len(results) == 1


def test_rejects_mismatched_chunk_and_embedding_counts(vector_store):
    with pytest.raises(ValueError, match="number of chunks"):
        vector_store.upsert_chunks(
            workspace_id=uuid4(),
            document_id=uuid4(),
            chunks=["One chunk"],
            embeddings=[],
            uploaded_by_user_id=uuid4(),
        )


def test_rejects_invalid_embedding_dimensions(vector_store):
    with pytest.raises(ValueError, match="dimensions"):
        vector_store.upsert_chunks(
            workspace_id=uuid4(),
            document_id=uuid4(),
            chunks=["Test content"],
            embeddings=[[0.1, 0.2, 0.3]],
            uploaded_by_user_id=uuid4(),
        )


def test_rejects_empty_chunk(vector_store):
    with pytest.raises(ValueError, match="cannot be empty"):
        vector_store.upsert_chunks(
            workspace_id=uuid4(),
            document_id=uuid4(),
            chunks=["   "],
            embeddings=[make_vector()],
            uploaded_by_user_id=uuid4(),
        )


def test_rejects_invalid_search_limit(vector_store):
    with pytest.raises(ValueError, match="at least 1"):
        vector_store.search(
            workspace_id=uuid4(),
            query_vector=make_vector(),
            limit=0,
        )


def test_delete_document_chunks(vector_store):
    workspace_id = uuid4()
    document_id = uuid4()

    vector_store.upsert_chunks(
        workspace_id=workspace_id,
        document_id=document_id,
        chunks=["Content to delete."],
        embeddings=[make_vector()],
        uploaded_by_user_id=uuid4(),
    )

    vector_store.delete_document_chunks(
        workspace_id=workspace_id,
        document_id=document_id,
    )

    results = vector_store.search(
        workspace_id=workspace_id,
        query_vector=make_vector(),
    )

    assert results == []
