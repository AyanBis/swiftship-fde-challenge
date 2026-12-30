"""Health and readiness endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import ConfigurationError, get_settings
from app.database.session import check_database_connectivity
from app.schemas.health import DatabaseHealthResponse, HealthResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service health check",
)
def health_check() -> HealthResponse:
    """Return service liveness metadata."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/health/db",
    response_model=DatabaseHealthResponse,
    summary="Database connectivity health check",
)
def database_health_check() -> DatabaseHealthResponse | JSONResponse:
    """Verify PostgreSQL connectivity via SELECT 1."""
    settings = get_settings()
    now = datetime.now(timezone.utc)

    try:
        _, detail = check_database_connectivity()
        return DatabaseHealthResponse(
            status="ok",
            database="connected",
            pool_mode="serverless" if settings.is_vercel else settings.db_pool_mode,
            detail=detail,
            timestamp=now,
        )
    except ConfigurationError as exc:
        payload = DatabaseHealthResponse(
            status="unconfigured",
            database="unconfigured",
            pool_mode=settings.db_pool_mode,
            detail=str(exc),
            timestamp=now,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(mode="json"),
        )
    except SQLAlchemyError as exc:
        payload = DatabaseHealthResponse(
            status="error",
            database="unreachable",
            pool_mode=settings.db_pool_mode,
            detail=f"Database connectivity check failed: {exc.__class__.__name__}",
            timestamp=now,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(mode="json"),
        )
