
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Notepedia"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000"

    document_storage_backend: str = "local"
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "notepedia-documents"

    database_url: str = (
        "postgresql+asyncpg://postgres:password@localhost:5432/notepedia"
    )

    # Supabase authentication
    supabase_url: str = ""
    supabase_anon_key: str = ""

    gemini_api_key: str = ""
    gemini_model: str = ""
    gemini_embedding_model: str = "gemini-embedding-001"
    
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""

    redis_url: str = "redis://localhost:6379/0"

    # Document storage
    document_storage_dir: Path = Path("storage/uploads") # pyright: ignore[reportUndefinedVariable]
    max_document_size_bytes: int = 10 * 1024 * 1024
@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
