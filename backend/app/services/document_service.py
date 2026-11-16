
import asyncio
import logging
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document
from app.rag.retrieval.qdrant import QdrantVectorStore
from app.services.storage_service import LocalDocumentStorage
from app.services.workspace_service import require_workspace_role

logger = logging.getLogger(__name__)


async def create_document(
    session: AsyncSession,
    workspace_id: UUID,
    user_id: UUID,
    original_filename: str,
    mime_type: str,
    size_bytes: int,
    storage_key: str,
) -> Document:
    await require_workspace_role(
        session,
        workspace_id,
        user_id,
        minimum_role="editor",
    )

    document = Document(
        workspace_id=workspace_id,
        uploaded_by_user_id=user_id,
        original_filename=original_filename,
        mime_type=mime_type,
        size_bytes=size_bytes,
        storage_key=storage_key,
    )

    try:
        session.add(document)
        await session.commit()
        await session.refresh(document)
    except Exception:
        await session.rollback()
        raise

    return document


async def claim_document_for_processing(
    session: AsyncSession,
    document_id: UUID,
) -> bool:
    """Atomically claim an uploaded document for processing."""

    statement = (
        update(Document)
        .where(
            Document.id == document_id,
            Document.processing_status == "uploaded",
        )
        .values(processing_status="processing")
    )

    try:
        result = await session.execute(statement)
        await session.commit()
    except Exception:
        await session.rollback()
        raise

    return result.rowcount == 1 # pyright: ignore[reportAttributeAccessIssue]


async def list_workspace_documents(
    session: AsyncSession,
    workspace_id: UUID,
    user_id: UUID,
) -> list[Document]:
    await require_workspace_role(
        session,
        workspace_id,
        user_id,
        minimum_role="viewer",
    )

    result = await session.execute(
        select(Document)
        .where(Document.workspace_id == workspace_id)
        .order_by(Document.created_at.desc())
    )

    return list(result.scalars().all())


async def get_workspace_document(
    session: AsyncSession,
    workspace_id: UUID,
    document_id: UUID,
    user_id: UUID,
) -> Document:
    await require_workspace_role(
        session,
        workspace_id,
        user_id,
        minimum_role="viewer",
    )

    result = await session.execute(
        select(Document).where(
            Document.id == document_id,
            Document.workspace_id == workspace_id,
        )
    )

    document = result.scalar_one_or_none()

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    return document


async def delete_workspace_document(
    session: AsyncSession,
    workspace_id: UUID,
    document_id: UUID,
    user_id: UUID,
    storage: LocalDocumentStorage,
    vector_store: QdrantVectorStore,
) -> None:
    """Delete a document and its associated vectors and stored file."""

    await require_workspace_role(
        session,
        workspace_id,
        user_id,
        minimum_role="editor",
    )

    result = await session.execute(
        select(Document).where(
            Document.id == document_id,
            Document.workspace_id == workspace_id,
        )
    )

    document = result.scalar_one_or_none()

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    storage_key = document.storage_key

    # Remove vectors before deleting database metadata.
    # If Qdrant fails, preserve the document for a retry.
    await asyncio.to_thread(
        vector_store.delete_document_chunks,
        workspace_id,
        document_id,
    )

    try:
        await session.delete(document)
        await session.commit()
    except Exception:
        await session.rollback()
        raise

    try:
        await storage.delete(storage_key)
    except Exception:
        logger.exception(
            "Failed to delete stored document file: %s",
            storage_key,
        )
