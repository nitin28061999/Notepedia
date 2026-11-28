
import logging
from pathlib import Path
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.session import AsyncSessionLocal, get_db
from app.rag.retrieval.qdrant import QdrantVectorStore, get_vector_store
from app.schemas.document import DocumentResponse
from app.services.document_ingestion_service import ingest_document
from app.services.document_service import (
    create_document,
    delete_workspace_document,
    get_workspace_document,
    list_workspace_documents,
)
from app.services.storage_service import (
    DocumentStorage,
    get_document_storage,
)
from app.services.workspace_service import require_workspace_role

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/workspaces/{workspace_id}/documents",
    tags=["Documents"],
)


async def process_document_in_background(
    document_id: UUID,
) -> None:
    """Process an uploaded document using an independent DB session."""

    try:
        async with AsyncSessionLocal() as session:
            await ingest_document(
                session=session,
                document_id=document_id,
            )

    except Exception:
        logger.exception(
            "Background document processing failed: %s",
            document_id,
        )


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_workspace_document(
    workspace_id: UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    storage: DocumentStorage = Depends(get_document_storage),
) -> DocumentResponse:
    # Check workspace permissions before writing anything to storage.
    await require_workspace_role(
        session=session,
        workspace_id=workspace_id,
        user_id=user["id"],
        minimum_role="editor",
    )

    original_filename = (file.filename or "").strip()

    if (
        not original_filename
        or len(original_filename) > 255
        or "\x00" in original_filename
        or "/" in original_filename
        or "\\" in original_filename
        or Path(original_filename).name != original_filename
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid document filename.",
        )

    mime_type = (file.content_type or "").split(";", maxsplit=1)[0]
    mime_type = mime_type.strip().lower()

    storage_key, size_bytes = await storage.save(
        workspace_id=workspace_id,
        file=file,
    )

    try:
        document = await create_document(
            session=session,
            workspace_id=workspace_id,
            user_id=user["id"],
            original_filename=original_filename,
            mime_type=mime_type,
            size_bytes=size_bytes,
            storage_key=storage_key,
        )
    except Exception:
        try:
            await storage.delete(storage_key)
        except Exception:
            logger.exception(
                "Failed to clean up uploaded file after database failure."
            )
        raise

    # Schedule ingestion after the upload response is sent.
    background_tasks.add_task(
        process_document_in_background,
        document.id,
    )

    return DocumentResponse.model_validate(document)


@router.get("", response_model=list[DocumentResponse])
async def list_documents(
    workspace_id: UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[DocumentResponse]:
    documents = await list_workspace_documents(
        session=session,
        workspace_id=workspace_id,
        user_id=user["id"],
    )

    return [
        DocumentResponse.model_validate(document)
        for document in documents
    ]


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    workspace_id: UUID,
    document_id: UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> DocumentResponse:
    document = await get_workspace_document(
        session=session,
        workspace_id=workspace_id,
        document_id=document_id,
        user_id=user["id"],
    )

    return DocumentResponse.model_validate(document)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_document(
    workspace_id: UUID,
    document_id: UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    storage: DocumentStorage = Depends(get_document_storage),
    vector_store: QdrantVectorStore = Depends(get_vector_store),
) -> Response:
    await delete_workspace_document(
        session=session,
        workspace_id=workspace_id,
        document_id=document_id,
        user_id=user["id"],
        storage=storage, # pyright: ignore[reportArgumentType]
        vector_store=vector_store,
    )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
