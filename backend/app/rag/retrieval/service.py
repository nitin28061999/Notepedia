import asyncio
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document
from app.rag.embeddings.gemini import GeminiEmbeddingService
from app.rag.retrieval.qdrant import QdrantVectorStore
from app.schemas.chat import ChatSource
from app.services.workspace_service import require_workspace_role


class RAGRetrievalService:
    """Retrieve workspace document chunks and build grounded context."""

    def __init__(
        self,
        embedding_service: GeminiEmbeddingService | None = None,
    ) -> None:
        self.embedding_service = (
            embedding_service or GeminiEmbeddingService()
        )

    async def retrieve(
        self,
        session: AsyncSession,
        workspace_id: UUID,
        user_id: UUID,
        question: str,
        vector_store: QdrantVectorStore,
        top_k: int = 5,
        document_ids: list[UUID] | None = None,
    ) -> tuple[str, list[ChatSource]]:
        """Retrieve relevant chunks from ready documents in a workspace."""

        await require_workspace_role(
            session,
            workspace_id,
            user_id,
            minimum_role="viewer",
        )

        if not question.strip():
            raise ValueError("Question cannot be empty.")

        if top_k < 1:
            raise ValueError("Retrieval limit must be at least 1.")

        statement = select(Document).where(
            Document.workspace_id == workspace_id,
            Document.processing_status == "ready",
        )

        if document_ids is not None:
            if not document_ids:
                return "", []

            statement = statement.where(
                Document.id.in_(set(document_ids))
            )

        result = await session.execute(statement)
        documents = result.scalars().all()

        documents_by_id = {
            document.id: document
            for document in documents
        }

        if document_ids is not None:
            requested_ids = set(document_ids)

            if requested_ids != set(documents_by_id):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=(
                        "One or more selected documents are unavailable."
                    ),
                )

        if not documents_by_id:
            return "", []

        query_vector = await asyncio.to_thread(
            self.embedding_service.embed_query,
            question,
        )

        if document_ids is None:
            points = await asyncio.to_thread(
                vector_store.search,
                workspace_id,
                query_vector,
                top_k,
            )
        else:
            search_results = await asyncio.gather(
                *[
                    asyncio.to_thread(
                        vector_store.search,
                        workspace_id,
                        query_vector,
                        top_k,
                        document_id,
                    )
                    for document_id in documents_by_id
                ]
            )

            points = [
                point
                for document_points in search_results
                for point in document_points
            ]

            points.sort(
                key=lambda point: point.score,
                reverse=True,
            )
            points = points[:top_k]

        sources: list[ChatSource] = []
        context_parts: list[str] = []

        for point in points:
            payload = point.payload or {}

            try:
                result_workspace_id = UUID(payload["workspace_id"])
                result_document_id = UUID(payload["document_id"])
                chunk_index = int(payload["chunk_index"])
                chunk_text = payload["text"]
            except (KeyError, TypeError, ValueError):
                continue

            if result_workspace_id != workspace_id:
                continue

            document = documents_by_id.get(result_document_id)

            if document is None:
                continue

            if not isinstance(chunk_text, str) or not chunk_text.strip():
                continue

            if chunk_index < 0:
                continue

            source = ChatSource(
                document_id=document.id,
                filename=document.original_filename,
                chunk_number=chunk_index + 1,
                excerpt=chunk_text,
            )

            sources.append(source)

            context_parts.append(
                f"[Source {len(sources)}: {source.filename}, "
                f"chunk {source.chunk_number}]\n"
                f"{source.excerpt}"
            )

        return "\n\n".join(context_parts), sources
