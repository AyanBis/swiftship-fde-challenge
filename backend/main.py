"""SWIFTSHIP FastAPI application entry point."""

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.health import router as health_router
from app.api.routes.v1 import api_v1_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger("swiftship.app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Validate required configuration on application startup."""
    cfg = get_settings()
    cfg.validate_startup()
    logger.info(
        "SWIFTSHIP backend started",
        extra={"environment": cfg.app_env, "version": cfg.app_version},
    )
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = get_settings()
    application = FastAPI(
        title=f"{cfg.app_name} API",
        description="Enterprise Logistics Operations Intelligence and Financial Reconciliation Platform",
        version=cfg.app_version,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Request-ID", "X-API-Key"],
    )

    @application.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["x-request-id"] = request_id
        logger.info(
            "HTTP request completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    register_exception_handlers(application)

    # Root /api/health and /api/health/db plus versioned /api/v1/* routes.
    application.include_router(health_router, prefix="/api")
    application.include_router(api_v1_router, prefix=cfg.api_v1_prefix)

    return application


app = create_app()
