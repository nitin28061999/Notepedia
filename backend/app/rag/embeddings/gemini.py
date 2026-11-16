
from google import genai
from google.genai import types

from app.core.config import get_settings


class GeminiEmbeddingService:
    """Generate document embeddings using Google's Gemini API."""

    VECTOR_DIMENSIONS = 768
    MAX_BATCH_SIZE = 100
    TASK_TYPE = "RETRIEVAL_DOCUMENT"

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
        """Generate an embedding for a single document text."""

        embeddings = self.embed_texts([text])
        return embeddings[0]

    def embed_texts(
        self,
        texts: list[str],
    ) -> list[list[float]]:
        """Generate embeddings for multiple document chunks."""

        if not texts:
            return []

        if any(not text.strip() for text in texts):
            raise ValueError(
                "Embedding input cannot contain empty text."
            )

        all_embeddings: list[list[float]] = []

        for start in range(0, len(texts), self.MAX_BATCH_SIZE):
            batch = texts[
                start : start + self.MAX_BATCH_SIZE
            ]

            response = self.client.models.embed_content(
                model=self.model,
                contents=batch,
                config=types.EmbedContentConfig(
                    task_type=self.TASK_TYPE,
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
