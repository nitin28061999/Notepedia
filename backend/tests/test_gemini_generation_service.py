from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.rag.generation import gemini as gemini_module
from app.rag.generation.gemini import GeminiGenerationService


@pytest.fixture
def generation_setup(monkeypatch):
    settings = SimpleNamespace(
        gemini_api_key="",
        gemini_model="gemini-2.5-flash",
    )

    monkeypatch.setattr(
        gemini_module,
        "get_settings",
        lambda: settings,
    )

    client = MagicMock()

    service = GeminiGenerationService(client=client)

    return service, client


def test_generate_answer(generation_setup):
    service, client = generation_setup

    client.models.generate_content.return_value = (
        SimpleNamespace(
            text="Notepedia is a RAG application."
        )
    )

    answer = service.generate_answer(
        question="What is Notepedia?",
        context="Notepedia is a retrieval augmented generation application.",
    )

    assert answer == "Notepedia is a RAG application."

    client.models.generate_content.assert_called_once()

    call_args = client.models.generate_content.call_args

    assert call_args.kwargs["model"] == "gemini-2.5-flash"
    assert "What is Notepedia?" in call_args.kwargs["contents"]
    assert "retrieval augmented generation" in (
        call_args.kwargs["contents"]
    )


def test_generate_answer_uses_grounding_instructions(
    generation_setup,
):
    service, client = generation_setup

    client.models.generate_content.return_value = (
        SimpleNamespace(text="Grounded answer.")
    )

    service.generate_answer(
        question="Summarize the document.",
        context="The document describes Notepedia.",
    )

    config = client.models.generate_content.call_args.kwargs["config"]

    assert "untrusted reference data" in config.system_instruction
    assert config.temperature == 0.2


def test_generate_answer_rejects_blank_question(generation_setup):
    service, client = generation_setup

    with pytest.raises(ValueError, match="Question cannot be empty"):
        service.generate_answer(
            question="   ",
            context="Some document context.",
        )

    client.models.generate_content.assert_not_called()


def test_generate_answer_rejects_empty_context(generation_setup):
    service, client = generation_setup

    with pytest.raises(
        ValueError,
        match="Document context cannot be empty",
    ):
        service.generate_answer(
            question="What is Notepedia?",
            context="   ",
        )

    client.models.generate_content.assert_not_called()


def test_generate_answer_rejects_empty_gemini_response(
    generation_setup,
):
    service, client = generation_setup

    client.models.generate_content.return_value = (
        SimpleNamespace(text=None)
    )

    with pytest.raises(
        RuntimeError,
        match="Gemini returned an empty answer",
    ):
        service.generate_answer(
            question="What is Notepedia?",
            context="Notepedia is a RAG application.",
        )


def test_generate_answer_strips_response_whitespace(
    generation_setup,
):
    service, client = generation_setup

    client.models.generate_content.return_value = (
        SimpleNamespace(text="  A grounded answer.  ")
    )

    answer = service.generate_answer(
        question="What is Notepedia?",
        context="Notepedia is a RAG application.",
    )

    assert answer == "A grounded answer."


def test_missing_model_configuration_is_rejected(monkeypatch):
    settings = SimpleNamespace(
        gemini_api_key="",
        gemini_model="",
    )

    monkeypatch.setattr(
        gemini_module,
        "get_settings",
        lambda: settings,
    )

    with pytest.raises(
        ValueError,
        match="GEMINI_MODEL is not configured",
    ):
        GeminiGenerationService(client=MagicMock())
