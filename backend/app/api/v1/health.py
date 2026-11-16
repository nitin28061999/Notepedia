from fastapi import APIRouter

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Return basic application health."""

    return {
        "status": "healthy",
        "application": "Notepedia",
    }
