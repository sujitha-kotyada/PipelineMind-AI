"""Health check endpoint confirming application and PostgreSQL readiness."""

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app.core.config import get_settings
from app.db.session import check_database_connectivity

router = APIRouter(prefix="/api", tags=["health"])


class DatabaseStatus(BaseModel):
    """Sanitized PostgreSQL connectivity status."""

    connected: bool
    database_name: str | None = None
    database_user: str | None = None
    server_version: str | None = None
    error: str | None = None


class HealthResponse(BaseModel):
    """Typed response contract for /api/health."""

    status: str
    app_name: str
    environment: str
    database: DatabaseStatus


@router.get("/health", response_model=HealthResponse)
def get_health(response: Response) -> HealthResponse:
    """Verify FastAPI is running and PostgreSQL responds to a live query."""
    settings = get_settings()
    db_health = check_database_connectivity()

    if not db_health.connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="healthy" if db_health.connected else "degraded",
        app_name=settings.app_name,
        environment=settings.app_env,
        database=DatabaseStatus(
            connected=db_health.connected,
            database_name=db_health.database_name,
            database_user=db_health.database_user,
            server_version=db_health.server_version,
            error=db_health.error,
        ),
    )
