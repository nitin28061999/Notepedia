
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.rag.embeddings import gemini as gemini_module
from app.rag.embeddings.gemini import GeminiEmbeddingService


@pytest.fixture
def embedding_setup(monkeypatch):
    settings = SimpleNamespace(
        gemini_api_key="",
        gemini_embedding_model="gemini-embedding-001",
    )

    monkeypatch.setattr(
        gemini_module,
        "get_settings",
        lambda: settings,
    )

    client = MagicMock()

    service = GeminiEmbeddingService(client=client)

    return service, client


def make_embedding(values=None):
    if values is None:
        values = [0.1] * 768

    return SimpleNamespace(values=values)


def make_response(count):
    return SimpleNamespace(
        embeddings=[make_embedding() for _ in range(count)]
    )


def test_embed_single_text(embedding_setup):
    service, client = embedding_setup

    client.models.embed_content.return_value = make_response(1)

    embedding = service.embed_text("Notepedia is a RAG application.")

    assert len(embedding) == 768
    assert all(value == 0.1 for value in embedding)
    client.models.embed_content.assert_called_once()


def test_embed_multiple_texts(embedding_setup):
    service, client = embedding_setup

    client.models.embed_content.return_value = make_response(2)

    embeddings = service.embed_texts(
        [
            "First document chunk.",
            "Second document chunk.",
        ]
    )

    assert len(embeddings) == 2
    assert all(len(vector) == 768 for vector in embeddings)
    client.models.embed_content.assert_called_once()


def test_empty_input_returns_empty_list(embedding_setup):
    service, client = embedding_setup

    result = service.embed_texts([])

    assert result == []
    client.models.embed_content.assert_not_called()


def test_blank_text_is_rejected(embedding_setup):
    service, client = embedding_setup

    with pytest.raises(ValueError, match="cannot contain empty text"):
        service.embed_texts(["Valid text.", "   "])

    client.models.embed_content.assert_not_called()


def test_batching_more_than_100_texts(embedding_setup):
    service, client = embedding_setup

    client.models.embed_content.side_effect = (
        lambda **kwargs: make_response(len(kwargs["contents"]))
    )

    texts = [f"Document chunk {index}" for index in range(101)]

    embeddings = service.embed_texts(texts)

    assert len(embeddings) == 101
    assert client.models.embed_content.call_count == 2

    first_batch = client.models.embed_content.call_args_list[0]
    second_batch = client.models.embed_content.call_args_list[1]

    assert len(first_batch.kwargs["contents"]) == 100
    assert len(second_batch.kwargs["contents"]) == 1


def test_unexpected_embedding_count_is_rejected(embedding_setup):
    service, client = embedding_setup

    client.models.embed_content.return_value = make_response(1)

    with pytest.raises(
        RuntimeError,
        match="unexpected number of embeddings",
    ):
        service.embed_texts(["First chunk.", "Second chunk."])


def test_unexpected_vector_dimension_is_rejected(embedding_setup):
    service, client = embedding_setup

    client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[make_embedding([0.1] * 512)]
    )

    with pytest.raises(
        RuntimeError,
        match="unexpected vector dimension",
    ):
        service.embed_text("Test document.")

def test_embed_query_uses_retrieval_query_task(embedding_setup):
    service, client = embedding_setup

    client.models.embed_content.return_value = make_response(1)

    embedding = service.embed_query(
        "What is Notepedia?"
    )

    assert len(embedding) == 768

    config = client.models.embed_content.call_args.kwargs["config"]

    assert config.task_type == "RETRIEVAL_QUERY"
    assert config.output_dimensionality == 768


def test_document_embeddings_use_retrieval_document_task(
    embedding_setup,
):
    service, client = embedding_setup

    client.models.embed_content.return_value = make_response(1)

    service.embed_text("Notepedia document content.")

    config = client.models.embed_content.call_args.kwargs["config"]

    assert config.task_type == "RETRIEVAL_DOCUMENT"


def test_embed_query_rejects_blank_text(embedding_setup):
    service, client = embedding_setup

    with pytest.raises(
        ValueError,
        match="cannot contain empty text",
    ):
        service.embed_query("   ")

    client.models.embed_content.assert_not_called()
