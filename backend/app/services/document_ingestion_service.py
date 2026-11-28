
"""Orchestrate document ingestion into the vector database."""

import asyncio
import logging
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document  # pyright: ignore[reportMissingImports]
from app.rag.embeddings.gemini import GeminiEmbeddingService  # pyright: ignore[reportMissingImports]
from app.rag.retrieval.qdrant import QdrantVectorStore  # pyright: ignore[reportMissingImports]
from app.services.document_processing_service import (
    process_document,
    process_document_from_storage,
)  # pyright: ignore[reportMissingImports]
from app.services.document_service import claim_document_for_processing  # pyright: ignore[reportMissingImports]
from app.services.storage_service import (
    DocumentStorage,
    LocalDocumentStorage,
    get_document_storage,
)

logger = logging.getLogger(__name__)


async def _document_exists(
    session: AsyncSession,
    document_id: UUID,
) -> bool:
    """Check whether the document still exists."""

    result = await session.execute(
        select(Document.id).where(Document.id == document_id)
    )
    return result.scalar_one_or_none() is not None


async def _update_processing_status(
    session: AsyncSession,
    document_id: UUID,
    new_status: str,
) -> bool:
    """Update status only while the document is processing."""

    statement = (
        update(Document)
        .where(
            Document.id == document_id,
            Document.processing_status == "processing",
        )
        .values(processing_status=new_status)
    )

    try:
        result = await session.execute(statement)
        await session.commit()
    except Exception:
        await session.rollback()
        raise

    return result.rowcount == 1  # pyright: ignore[reportAttributeAccessIssue]


async def ingest_document(
    session: AsyncSession,
    document_id: UUID,
    storage: DocumentStorage | None = None,
    embedding_service: GeminiEmbeddingService | None = None,
    vector_store: QdrantVectorStore | None = None,
) -> bool:
    """Extract, embed, and index a document.

    Returns False if the document cannot be claimed or no longer exists.
    Returns True when ingestion completes successfully.
    Raises processing errors after marking the document failed.
    """

    claimed = await claim_document_for_processing(
        session,
        document_id,
    )

    if not claimed:
        logger.info(
            "Document was not claimed for ingestion: %s",
            document_id,
        )
        return False

    document = await session.get(Document, document_id)

    if document is None:
        logger.info(
            "Document was deleted after being claimed: %s",
            document_id,
        )
        return False

    workspace_id = document.workspace_id
    uploaded_by_user_id = document.uploaded_by_user_id
    original_filename = document.original_filename
    storage_key = document.storage_key

    active_vector_store: QdrantVectorStore | None = None

    try:
        active_storage = storage or get_document_storage()
        active_embedding_service = (
            embedding_service or GeminiEmbeddingService()
        )
        active_vector_store = vector_store or QdrantVectorStore()

        if isinstance(active_storage, LocalDocumentStorage):
            chunks = await asyncio.to_thread(
                process_document,
                storage_key,
                storage=active_storage,
                filename=original_filename,
            )
        else:
            chunks = await process_document_from_storage(
                storage_key,
                filename=original_filename,
                storage=active_storage,
            )

        if not await _document_exists(session, document_id):
            logger.info(
                "Document was deleted during text extraction: %s",
                document_id,
            )
            return False

        embeddings = await asyncio.to_thread(
            active_embedding_service.embed_texts,
            chunks,
        )

        if len(chunks) != len(embeddings):
            raise ValueError(
                "The number of generated embeddings does not "
                "match the number of document chunks."
            )

        if not await _document_exists(session, document_id):
            logger.info(
                "Document was deleted during embedding: %s",
                document_id,
            )
            return False

        await asyncio.to_thread(
            active_vector_store.upsert_chunks, # pyright: ignore[reportOptionalMemberAccess]
            workspace_id,
            document_id,
            chunks,
            embeddings,
            uploaded_by_user_id,
        )

        updated = await _update_processing_status(
            session,
            document_id,
            "ready",
        )

        if not updated:
            # The document may have been deleted while Qdrant was
            # indexing it. Remove any vectors created by this worker.
            await asyncio.to_thread(
                active_vector_store.delete_document_chunks, # pyright: ignore[reportOptionalMemberAccess]
                workspace_id,
                document_id,
            )
            logger.info(
                "Document disappeared before ingestion completed: %s",
                document_id,
            )
            return False

        logger.info(
            "Document ingestion completed: %s (%s chunks)",
            document_id,
            len(chunks),
        )
        return True

    except Exception:
        logger.exception(
            "Document ingestion failed: %s",
            document_id,
        )

        try:
            await _update_processing_status(
                session,
                document_id,
                "failed",
            )
        except Exception:
            logger.exception(
                "Could not mark document as failed: %s",
                document_id,
            )

        if active_vector_store is not None:
            try:
                await asyncio.to_thread(
                    active_vector_store.delete_document_chunks,
                    workspace_id,
                    document_id,
                )
            except Exception:
                logger.exception(
                    "Could not clean up document vectors: %s",
                    document_id,
                )

        raise
