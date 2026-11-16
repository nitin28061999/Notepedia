
import asyncio
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.session import get_db
from app.rag.generation.gemini import GeminiGenerationService
from app.rag.retrieval.qdrant import QdrantVectorStore, get_vector_store
from app.rag.retrieval.service import RAGRetrievalService
from app.schemas.chat import ChatRequest, ChatResponse, ChatSource

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/workspaces/{workspace_id}/chat",
    tags=["Chat"],
)

NO_CONTEXT_ANSWER = (
    "I couldn't find relevant information in the available "
    "workspace documents. Please try another question or upload "
    "a relevant document."
)


def get_retrieval_service() -> RAGRetrievalService:
    """Provide the RAG retrieval service."""

    return RAGRetrievalService()


def get_generation_service() -> GeminiGenerationService:
    """Create the Gemini answer-generation service."""

    return GeminiGenerationService()


@router.post("", response_model=ChatResponse)
async def chat_with_workspace(
    workspace_id: UUID,
    request: ChatRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    vector_store: QdrantVectorStore = Depends(get_vector_store),
    retrieval_service: RAGRetrievalService = Depends(
        get_retrieval_service
    ),
) -> ChatResponse:
    """Answer a question using the accessible workspace documents."""

    context, sources = await retrieval_service.retrieve(
        session=session,
        workspace_id=workspace_id,
        user_id=user["id"],
        question=request.question,
        vector_store=vector_store,
        top_k=request.top_k,
        document_ids=request.document_ids,
    )

    if not context:
        return ChatResponse(
            answer=NO_CONTEXT_ANSWER,
            sources=[],
        )

    generation_service = get_generation_service()

    try:
        answer = await asyncio.to_thread(
            generation_service.generate_answer,
            request.question,
            context,
        )
    except Exception as exc:
        logger.exception("Gemini answer generation failed.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to generate an answer at this time.",
        ) from exc

    return ChatResponse(
        answer=answer,
        sources=[
            ChatSource.model_validate(source)
            for source in sources
        ],
    )
