
import sys
from pathlib import Path

import pytest

# Make the backend package importable when pytest is run from the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.chunking_service import (
    ChunkingConfig,
    chunk_text,
    normalize_text,
)


def test_chunk_text_splits_long_text():
    text = "abcdefghijklmnopqrst"
    config = ChunkingConfig(chunk_size=10, chunk_overlap=2)

    chunks = chunk_text(text, config)

    assert chunks == [
        "abcdefghij",
        "ijklmnopqr",
        "qrst",
    ]


def test_chunk_text_preserves_overlap():
    text = "abcdefghijklmnopqrst"
    config = ChunkingConfig(chunk_size=10, chunk_overlap=2)

    chunks = chunk_text(text, config)

    assert chunks[0][-2:] == chunks[1][:2]
    assert chunks[1][-2:] == chunks[2][:2]


def test_short_text_returns_single_chunk():
    text = "This is a short document."
    config = ChunkingConfig(chunk_size=100, chunk_overlap=20)

    assert chunk_text(text, config) == [text]


def test_empty_text_returns_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("   \n  ") == []


def test_normalize_text():
    text = "  Hello   world \r\n\r\n This   is \t a test.  "

    assert normalize_text(text) == "Hello world\n\nThis is a test."


def test_chunks_do_not_exceed_configured_size():
    text = "abcdefghijklmnopqrstuvwxyz" * 5
    config = ChunkingConfig(chunk_size=20, chunk_overlap=5)

    chunks = chunk_text(text, config)

    assert chunks
    assert all(len(chunk) <= config.chunk_size for chunk in chunks)


def test_invalid_chunk_size_raises_error():
    with pytest.raises(ValueError, match="Chunk size"):
        ChunkingConfig(chunk_size=0)


def test_negative_overlap_raises_error():
    with pytest.raises(ValueError, match="overlap"):
        ChunkingConfig(chunk_size=10, chunk_overlap=-1)


def test_overlap_equal_to_chunk_size_raises_error():
    with pytest.raises(ValueError, match="smaller than chunk size"):
        ChunkingConfig(chunk_size=10, chunk_overlap=10)


def test_overlap_greater_than_chunk_size_raises_error():
    with pytest.raises(ValueError, match="smaller than chunk size"):
        ChunkingConfig(chunk_size=10, chunk_overlap=11)
