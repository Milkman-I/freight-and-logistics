from fastapi import APIRouter

from app.core.errors import ServiceUnavailableError
from app.db.session import check_db_ready

router = APIRouter(tags=["health"])


@router.get("/health")
def get_health() -> dict[str, str]:
    """Liveness probe for the API service."""
    return {"status": "ok"}


@router.get("/ready")
async def get_readiness() -> dict[str, str]:
    """Readiness probe verifying PostgreSQL connectivity."""
    if not await check_db_ready():
        raise ServiceUnavailableError(
            "database_unavailable",
            "Database connectivity check failed.",
        )
    return {"status": "ready"}
