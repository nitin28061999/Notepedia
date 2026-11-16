from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    """Request to ask a question about workspace documents."""

    question: str = Field(min_length=1, max_length=10_000)
    document_ids: list[UUID] | None = None
    top_k: int = Field(default=5, ge=1, le=10)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        """Reject questions containing only whitespace."""

        question = value.strip()

        if not question:
            raise ValueError("Question cannot be empty.")

        return question


class ChatSource(BaseModel):
    """A document chunk used to generate an answer."""

    model_config = ConfigDict(from_attributes=True)

    document_id: UUID
    filename: str
    chunk_number: int = Field(ge=1)
    excerpt: str


class ChatResponse(BaseModel):
    """Answer and supporting document sources."""

    answer: str
    sources: list[ChatSource]
