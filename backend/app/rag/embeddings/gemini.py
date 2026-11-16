from google import genai
from google.genai import types

from app.core.config import get_settings


class GeminiEmbeddingService:
    """Generate document and query embeddings using Gemini."""

    VECTOR_DIMENSIONS = 768
    MAX_BATCH_SIZE = 100
    DOCUMENT_TASK_TYPE = "RETRIEVAL_DOCUMENT"
    QUERY_TASK_TYPE = "RETRIEVAL_QUERY"

    def __init__(self, client: genai.Client | None = None) -> None:
        settings = get_settings()

        if client is None:
            if not settings.gemini_api_key:
                raise ValueError(
                    "GEMINI_API_KEY is not configured."
                )

            client = genai.Client(
                api_key=settings.gemini_api_key
            )

        self.client = client
        self.model = settings.gemini_embedding_model

    def embed_text(self, text: str) -> list[float]:
        """Generate an embedding for one document text."""

        embeddings = self.embed_texts([text])
        return embeddings[0]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for document text batches."""

        return self._embed_texts(
            texts,
            task_type=self.DOCUMENT_TASK_TYPE,
        )

    def embed_query(self, query: str) -> list[float]:
        """Generate an embedding for a user's search query."""

        embeddings = self._embed_texts(
            [query],
            task_type=self.QUERY_TASK_TYPE,
        )
        return embeddings[0]

    def _embed_texts(
        self,
        texts: list[str],
        task_type: str,
    ) -> list[list[float]]:
        """Generate and validate embeddings in batches."""

        if not texts:
            return []

        if any(not text.strip() for text in texts):
            raise ValueError(
                "Embedding input cannot contain empty text."
            )

        all_embeddings: list[list[float]] = []

        for start in range(0, len(texts), self.MAX_BATCH_SIZE):
            batch = texts[start : start + self.MAX_BATCH_SIZE]

            response = self.client.models.embed_content(
                model=self.model,
                contents=batch,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=self.VECTOR_DIMENSIONS,
                ),
            )

            if not response.embeddings:
                raise RuntimeError(
                    "Gemini returned an empty embedding response."
                )

            if len(response.embeddings) != len(batch):
                raise RuntimeError(
                    "Gemini returned an unexpected number of embeddings."
                )

            for embedding in response.embeddings:
                if embedding.values is None:
                    raise RuntimeError(
                        "Gemini returned an embedding without values."
                    )

                vector = list(embedding.values)

                if len(vector) != self.VECTOR_DIMENSIONS:
                    raise RuntimeError(
                        "Gemini returned an unexpected vector dimension."
                    )

                all_embeddings.append(vector)

        return all_embeddings
