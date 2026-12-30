"""Proportionate access control and serverless-aware rate limiting for mutating endpoints."""

import hashlib
import hmac
import logging
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import Header, Request, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.database.session import get_engine

logger = logging.getLogger("swiftship.security")

_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
RATE_LIMIT_WINDOW_SECONDS = 60
RATE_LIMIT_MAX_MUTATIONS = 60
RATE_LIMIT_MAX_RECONCILE = 10
RATE_LIMIT_MAX_INGESTION = 30

_UPSERT_BUCKET_SQL = text(
    """
    INSERT INTO rate_limit_buckets (bucket_key, window_start, request_count)
    VALUES (:bucket_key, :now, 1)
    ON CONFLICT (bucket_key) DO UPDATE SET
        request_count = CASE
            WHEN rate_limit_buckets.window_start <= :cutoff THEN 1
            ELSE rate_limit_buckets.request_count + 1
        END,
        window_start = CASE
            WHEN rate_limit_buckets.window_start <= :cutoff THEN :now
            ELSE rate_limit_buckets.window_start
        END
    RETURNING request_count
    """
)


def resolve_client_ip(request: Request, *, trust_proxy: bool) -> str:
    """Resolve the caller IP safely, honoring forwarded headers only behind trusted proxies."""
    if trust_proxy:
        vercel_ip = request.headers.get("x-vercel-forwarded-for")
        if vercel_ip:
            candidate = vercel_ip.split(",")[0].strip()
            if candidate:
                return candidate

        real_ip = request.headers.get("x-real-ip")
        if real_ip and real_ip.strip():
            return real_ip.strip()

        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            parts = [p.strip() for p in forwarded_for.split(",") if p.strip()]
            if parts:
                return parts[0]

    return request.client.host if request.client and request.client.host else "unknown"


def classify_route_group(path: str) -> tuple[str, int]:
    """Return (route_group, max_requests_per_window) for a mutating route path."""
    if "/reconciliation/run" in path:
        return "reconcile", RATE_LIMIT_MAX_RECONCILE
    if "/ingestion/" in path:
        return "ingestion", RATE_LIMIT_MAX_INGESTION
    return "mutation", RATE_LIMIT_MAX_MUTATIONS


def hash_bucket_key(route_group: str, client_ip: str) -> str:
    """Hash client IP + route group so raw IPs and secrets are never stored."""
    return hashlib.sha256(f"{route_group}:{client_ip}".encode("utf-8")).hexdigest()


def _check_memory_rate_limit(bucket_key: str, max_requests: int, now_mono: float | None = None) -> None:
    now = now_mono if now_mono is not None else time.monotonic()
    bucket = _RATE_BUCKETS[bucket_key]
    while bucket and (now - bucket[0]) > RATE_LIMIT_WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= max_requests:
        raise AppError(
            message="Rate limit exceeded for mutating operations. Please retry shortly.",
            code="RATE_LIMIT_EXCEEDED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    bucket.append(now)


def _check_db_rate_limit(bucket_key: str, max_requests: int, now_utc: datetime) -> None:
    cutoff = now_utc - timedelta(seconds=RATE_LIMIT_WINDOW_SECONDS)
    engine = get_engine()
    with engine.begin() as conn:
        count = conn.execute(
            _UPSERT_BUCKET_SQL,
            {"bucket_key": bucket_key, "now": now_utc, "cutoff": cutoff},
        ).scalar_one()
    if int(count) > max_requests:
        raise AppError(
            message="Rate limit exceeded for mutating operations. Please retry shortly.",
            code="RATE_LIMIT_EXCEEDED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )


def enforce_rate_limit(
    request: Request,
    *,
    now_utc: datetime | None = None,
) -> None:
    """Apply shared PostgreSQL rate limiting with graceful in-memory fallback on store outage."""
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return

    trust_proxy = settings.is_vercel or settings.trust_proxy_headers
    client_ip = resolve_client_ip(request, trust_proxy=trust_proxy)
    route_group, max_requests = classify_route_group(request.url.path)
    bucket_key = hash_bucket_key(route_group, client_ip)
    current_utc = now_utc or datetime.now(timezone.utc)

    try:
        _check_db_rate_limit(bucket_key, max_requests, current_utc)
    except AppError:
        raise
    except SQLAlchemyError as exc:
        logger.warning(
            "Shared rate-limit store unavailable; falling back to per-instance memory window",
            extra={"error_type": type(exc).__name__, "route_group": route_group},
        )
        _check_memory_rate_limit(bucket_key, max_requests)


def get_auth_status_payload(x_api_key: str | None) -> dict[str, object]:
    """Evaluate caller authorization mode without ever exposing ADMIN_API_KEY."""
    settings = get_settings()
    configured = bool(settings.admin_api_key)
    if configured and x_api_key and hmac.compare_digest(x_api_key, settings.admin_api_key or ""):
        return {
            "mode": "operator",
            "authenticated": True,
            "mutations_configured": True,
        }
    return {
        "mode": "public_viewer",
        "authenticated": False,
        "mutations_configured": configured,
    }


def require_mutation_access(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Enforce ADMIN_API_KEY (fail-closed in production) and apply shared rate limiting."""
    settings = get_settings()

    if settings.app_env == "production" and not settings.admin_api_key:
        raise AppError(
            message="Production mutation authentication (ADMIN_API_KEY) is not configured.",
            code="AUTH_UNCONFIGURED",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if settings.admin_api_key:
        if not x_api_key or not hmac.compare_digest(x_api_key, settings.admin_api_key):
            raise AppError(
                message="Missing or invalid X-API-Key for mutating operation.",
                code="UNAUTHORIZED",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

    if settings.app_env == "test":
        return

    enforce_rate_limit(request)
