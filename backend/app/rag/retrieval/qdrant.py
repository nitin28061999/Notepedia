from collections.abc import Generator
from uuid import NAMESPACE_URL, UUID, uuid5

from qdrant_client import QdrantClient, models

from app.core.config import get_settings


class QdrantVectorStore:
    """Store and retrieve document chunk embeddings in Qdrant."""

    COLLECTION_NAME = "notepedia_chunks"
    VECTOR_DIMENSIONS = 768

    def __init__(
        self,
        client: QdrantClient | None = None,
    ) -> None:
        settings = get_settings()

        if client is None:
            if not settings.qdrant_url:
                raise ValueError("QDRANT_URL is not configured.")

            client = QdrantClient(
                url=settings.qdrant_url,
                api_key=settings.qdrant_api_key or None,
            )

        self.client = client

    def ensure_collection(self) -> None:
        """Create the collection if it does not already exist."""

        if self.client.collection_exists(self.COLLECTION_NAME):
            return

        self.client.create_collection(
            collection_name=self.COLLECTION_NAME,
            vectors_config=models.VectorParams(
                size=self.VECTOR_DIMENSIONS,
                distance=models.Distance.COSINE,
            ),
        )

    @staticmethod
    def _validate_vector(vector: list[float]) -> None:
        """Validate the embedding dimensions."""

        if len(vector) != QdrantVectorStore.VECTOR_DIMENSIONS:
            raise ValueError(
                f"Expected {QdrantVectorStore.VECTOR_DIMENSIONS} "
                f"dimensions, received {len(vector)}."
            )
    @staticmethod
    def _point_id(
        document_id: UUID,
        chunk_index: int,
    ) -> str:
        """Generate a deterministic ID for idempotent upserts."""

        return str(
            uuid5(
                NAMESPACE_URL,
                f"notepedia:{document_id}:{chunk_index}",
            )
        )

    def upsert_chunks(
        self,
        workspace_id: UUID,
        document_id: UUID,
        chunks: list[str],
        embeddings: list[list[float]],
        uploaded_by_user_id: UUID,
    ) -> None:
        """Store document chunks and their embeddings."""

        if len(chunks) != len(embeddings):
            raise ValueError(
                "The number of chunks must match the number of embeddings."
            )

        if not chunks:
            return

        if any(not chunk.strip() for chunk in chunks):
            raise ValueError("Chunk text cannot be empty.")

        for embedding in embeddings:
            self._validate_vector(embedding)

        self.ensure_collection()

        points = [
            models.PointStruct(
                id=self._point_id(document_id, index),
                vector=embedding,
                payload={
                    "workspace_id": str(workspace_id),
                    "document_id": str(document_id),
                    "uploaded_by_user_id": str(uploaded_by_user_id),
                    "chunk_index": index,
                    "text": chunk,
                },
            )
            for index, (chunk, embedding) in enumerate(
                zip(chunks, embeddings, strict=True)
            )
        ]

        self.client.upsert(
            collection_name=self.COLLECTION_NAME,
            points=points,
            wait=True,
        )

    def search(
        self,
        workspace_id: UUID,
        query_vector: list[float],
        limit: int = 5,
        document_id: UUID | None = None,
    ) -> list[models.ScoredPoint]:
        """Search chunks within a mandatory workspace boundary."""

        self._validate_vector(query_vector)

        if limit < 1:
            raise ValueError("Search limit must be at least 1.")

        conditions = [
            models.FieldCondition(
                key="workspace_id",
                match=models.MatchValue(value=str(workspace_id)),
            )
        ]

        if document_id is not None:
            conditions.append(
                models.FieldCondition(
                    key="document_id",
                    match=models.MatchValue(value=str(document_id)),
                )
            )

        response = self.client.query_points(
            collection_name=self.COLLECTION_NAME,
            query=query_vector,
            query_filter=models.Filter(must=conditions), # pyright: ignore[reportArgumentType]
            limit=limit,
            with_payload=True,
        )

        return response.points

    def delete_document_chunks(
        self,
        workspace_id: UUID,
        document_id: UUID,
    ) -> None:
        """Delete all vectors belonging to a document in a workspace."""

        if not self.client.collection_exists(self.COLLECTION_NAME):
            return

        self.client.delete(
            collection_name=self.COLLECTION_NAME,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="workspace_id",
                            match=models.MatchValue(
                                value=str(workspace_id)
                            ),
                        ),
                        models.FieldCondition(
                            key="document_id",
                            match=models.MatchValue(
                                value=str(document_id)
                            ),
                        ),
                    ]
                )
            ),
            wait=True,
        )

    def close(self) -> None:
        """Close the Qdrant client connection."""

        self.client.close()


def get_vector_store() -> Generator[QdrantVectorStore, None, None]:
    """Provide a Qdrant vector store and close its client after use."""

    vector_store = QdrantVectorStore()

    try:
        yield vector_store
    finally:
        vector_store.close()
