
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ChunkingConfig:
    """Configuration for document text chunking."""

    chunk_size: int = 1000
    chunk_overlap: int = 200

    def __post_init__(self) -> None:
        if self.chunk_size <= 0:
            raise ValueError("Chunk size must be greater than zero.")

        if self.chunk_overlap < 0:
            raise ValueError("Chunk overlap cannot be negative.")

        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("Chunk overlap must be smaller than chunk size.")


def normalize_text(text: str) -> str:
    """Normalize whitespace while preserving paragraph boundaries."""

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def chunk_text(
    text: str,
    config: ChunkingConfig | None = None,
) -> list[str]:
    """Split text into overlapping chunks of configured character length."""

    if config is None:
        config = ChunkingConfig()

    normalized_text = normalize_text(text)

    if not normalized_text:
        return []

    if len(normalized_text) <= config.chunk_size:
        return [normalized_text]

    chunks: list[str] = []
    start = 0
    text_length = len(normalized_text)
    step = config.chunk_size - config.chunk_overlap

    while start < text_length:
        end = min(start + config.chunk_size, text_length)

        chunk = normalized_text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end == text_length:
            break

        start += step

    return chunks
