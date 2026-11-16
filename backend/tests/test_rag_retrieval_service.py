from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.rag.retrieval import service as retrieval_module
from app.rag.retrieval.service import RAGRetrievalService


@pytest.fixture
def retrieval_setup(monkeypatch):
    embedding_service = MagicMock()
    embedding_service.embed_query.return_value = [0.1] * 768

    service = RAGRetrievalService(
        embedding_service=embedding_service
    )

    vector_store = MagicMock()
    vector_store.search.return_value = []

    monkeypatch.setattr(
        retrieval_module,
        "require_workspace_role",
        AsyncMock(return_value=(None, None)),
    )

    session = MagicMock()
    session.execute = AsyncMock()

    return service, session, vector_store, embedding_service


def make_document(
    workspace_id,
    document_id=None,
    filename="notes.pdf",
):
    return SimpleNamespace(
        id=document_id or uuid4(),
        workspace_id=workspace_id,
        original_filename=filename,
        processing_status="ready",
    )


def make_point(
    workspace_id,
    document_id,
    text="Relevant document content.",
    chunk_index=0,
    score=0.9,
):
    return SimpleNamespace(
        payload={
            "workspace_id": str(workspace_id),
            "document_id": str(document_id),
            "chunk_index": chunk_index,
            "text": text,
        },
        score=score,
    )


def configure_documents(session, documents):
    result = MagicMock()
    result.scalars.return_value.all.return_value = documents
    session.execute.return_value = result


@pytest.mark.asyncio
async def test_retrieve_returns_context_and_citations(retrieval_setup):
    service, session, vector_store, embedding_service = retrieval_setup

    workspace_id = uuid4()
    user_id = uuid4()
    document = make_document(
        workspace_id,
        filename="architecture.pdf",
    )

    configure_documents(session, [document])

    vector_store.search.return_value = [
        make_point(
            workspace_id,
            document.id,
            text="Notepedia uses retrieval augmented generation.",
            chunk_index=2,
        )
    ]

    context, sources = await service.retrieve(
        session=session,
        workspace_id=workspace_id,
        user_id=user_id,
        question="How does Notepedia work?",
        vector_store=vector_store,
    )

    assert "Notepedia uses retrieval augmented generation." in context
    assert len(sources) == 1
    assert sources[0].document_id == document.id
    assert sources[0].filename == "architecture.pdf"
    assert sources[0].chunk_number == 3

    embedding_service.embed_query.assert_called_once_with(
        "How does Notepedia work?"
    )

    retrieval_module.require_workspace_role.assert_awaited_once()


@pytest.mark.asyncio
async def test_retrieve_enforces_viewer_role(retrieval_setup):
    service, session, vector_store, _ = retrieval_setup
    configure_documents(session, [])
    await service.retrieve(
        session=session,
        workspace_id=uuid4(),
        user_id=uuid4(),
        question="Question?",
        vector_store=vector_store,
    )

    call_kwargs = (
        retrieval_module.require_workspace_role.await_args.kwargs
    )

    assert call_kwargs["minimum_role"] == "viewer"


@pytest.mark.asyncio
async def test_retrieve_returns_empty_when_no_ready_documents(
    retrieval_setup,
):
    service, session, vector_store, embedding_service = retrieval_setup

    configure_documents(session, [])

    context, sources = await service.retrieve(
        session=session,
        workspace_id=uuid4(),
        user_id=uuid4(),
        question="Question?",
        vector_store=vector_store,
    )

    assert context == ""
    assert sources == []
    embedding_service.embed_query.assert_not_called()
    vector_store.search.assert_not_called()


@pytest.mark.asyncio
async def test_retrieve_rejects_unavailable_selected_document(
    retrieval_setup,
):
    service, session, vector_store, embedding_service = retrieval_setup

    configure_documents(session, [])

    with pytest.raises(
        HTTPException,
        match="404",
    ):
        await service.retrieve(
            session=session,
            workspace_id=uuid4(),
            user_id=uuid4(),
            question="Question?",
            vector_store=vector_store,
            document_ids=[uuid4()],
        )

    embedding_service.embed_query.assert_not_called()
    vector_store.search.assert_not_called()


@pytest.mark.asyncio
async def test_retrieve_filters_untrusted_qdrant_payload(
    retrieval_setup,
):
    service, session, vector_store, _ = retrieval_setup

    workspace_id = uuid4()
    document = make_document(workspace_id)

    configure_documents(session, [document])

    vector_store.search.return_value = [
        make_point(
            uuid4(),
            document.id,
            text="Foreign workspace content.",
        ),
        make_point(
            workspace_id,
            uuid4(),
            text="Unknown document content.",
        ),
        make_point(
            workspace_id,
            document.id,
            text="Valid workspace content.",
        ),
    ]

    context, sources = await service.retrieve(
        session=session,
        workspace_id=workspace_id,
        user_id=uuid4(),
        question="Question?",
        vector_store=vector_store,
    )

    assert "Valid workspace content." in context
    assert "Foreign workspace content." not in context
    assert "Unknown document content." not in context
    assert len(sources) == 1


@pytest.mark.asyncio
async def test_retrieve_rejects_blank_question(retrieval_setup):
    service, session, vector_store, embedding_service = retrieval_setup

    with pytest.raises(ValueError, match="Question cannot be empty"):
        await service.retrieve(
            session=session,
            workspace_id=uuid4(),
            user_id=uuid4(),
            question="   ",
            vector_store=vector_store,
        )

    embedding_service.embed_query.assert_not_called()


@pytest.mark.asyncio
async def test_retrieve_selected_documents(retrieval_setup):
    service, session, vector_store, _ = retrieval_setup

    workspace_id = uuid4()
    first_document = make_document(
        workspace_id,
        filename="first.pdf",
    )
    second_document = make_document(
        workspace_id,
        filename="second.pdf",
    )

    configure_documents(
        session,
        [first_document, second_document],
    )

    vector_store.search.side_effect = [
        [
            make_point(
                workspace_id,
                first_document.id,
                text="First document content.",
                score=0.8,
            )
        ],
        [
            make_point(
                workspace_id,
                second_document.id,
                text="Second document content.",
                score=0.95,
            )
        ],
    ]

    context, sources = await service.retrieve(
        session=session,
        workspace_id=workspace_id,
        user_id=uuid4(),
        question="Compare these documents.",
        vector_store=vector_store,
        top_k=2,
        document_ids=[
            first_document.id,
            second_document.id,
        ],
    )

    assert len(sources) == 2
    assert sources[0].document_id == second_document.id
    assert context.index("Second document content.") < (
        context.index("First document content.")
    )
    assert vector_store.search.call_count == 2
