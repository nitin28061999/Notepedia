
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.auth import router as auth_router
from app.api.v1.chat import router as chat_router
from app.api.v1.documents import router as documents_router
from app.api.v1.health import router as health_router
from app.api.v1.workspaces import router as workspaces_router  # pyright: ignore[reportAttributeAccessIssue]
from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()

configure_logging()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    debug=settings.debug,
)

# Allow the local Next.js frontend to communicate with FastAPI.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in settings.cors_origins.split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents_router, prefix=settings.api_v1_prefix)

app.include_router(
    health_router,
    prefix=settings.api_v1_prefix,
)
app.include_router(
    auth_router,
    prefix=settings.api_v1_prefix,
)
app.include_router(
    workspaces_router,
    prefix=settings.api_v1_prefix,
)
app.include_router(
    chat_router,
    prefix=settings.api_v1_prefix,
)


@app.get("/")
async def root() -> dict[str, str]:
    """Return basic API information."""

    return {
        "application": settings.app_name,
        "message": "Welcome to Notepedia API",
        "docs": "/docs",
    }
