"""Proportionate access control and serverless-aware sliding-window rate limiting."""

import hashlib
import hmac
import ipaddress
import logging
import math
import random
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
RATE_LIMIT_RETENTION_SECONDS = 3600
RATE_LIMIT_MAX_MUTATIONS = 60
RATE_LIMIT_MAX_RECONCILE = 10
RATE_LIMIT_MAX_INGESTION = 30

_SEED_BUCKET_SQL = text(
    """
    INSERT INTO rate_limit_buckets (bucket_key, window_start, request_count, prev_window_start, prev_count)
    VALUES (:bucket_key, :curr_window, 0, NULL, 0)
    ON CONFLICT (bucket_key) DO NOTHING
    """
)

_LOCK_BUCKET_SQL = text(
    """
    SELECT window_start, request_count, prev_window_start, prev_count
    FROM rate_limit_buckets
    WHERE bucket_key = :bucket_key
    FOR UPDATE
    """
)

_UPDATE_BUCKET_SQL = text(
    """
    UPDATE rate_limit_buckets
    SET window_start = :curr_window,
        request_count = :curr_count,
        prev_window_start = :prev_window,
        prev_count = :prev_count
    WHERE bucket_key = :bucket_key
    """
)

_PRUNE_BUCKETS_SQL = text(
    """
    DELETE FROM rate_limit_buckets
    WHERE bucket_key IN (
        SELECT bucket_key
        FROM rate_limit_buckets
        WHERE window_start < :expire_before
        LIMIT :batch_limit
    )
    """
)


def _validate_ip(raw: str | None) -> str | None:
    if not raw:
        return None
    candidate = raw.strip()
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def resolve_client_ip(
    request: Request,
    *,
    trust_proxy: bool,
    is_vercel: bool = False,
) -> str:
    """Resolve and validate caller IP conservatively without trusting spoofable headers."""
    if is_vercel:
        vercel_ip = request.headers.get("x-vercel-forwarded-for")
        if vercel_ip:
            valid = _validate_ip(vercel_ip.split(",")[0])
            if valid:
                return valid
        real_ip = _validate_ip(request.headers.get("x-real-ip"))
        if real_ip:
            return real_ip

    if trust_proxy:
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            # Parse from the right (closest trusted hop) to prevent left-most spoofing.
            for part in reversed(forwarded_for.split(",")):
                valid = _validate_ip(part)
                if valid:
                    return valid

    direct_host = request.client.host if request.client else None
    return _validate_ip(direct_host) or "unknown"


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


def get_operator_fingerprint(x_api_key: str | None) -> str | None:
    """Return non-secret 8-char fingerprint for authenticated operator attribution."""
    if not x_api_key:
        return None
    digest = hashlib.sha256(x_api_key.encode("utf-8")).hexdigest()[:8]
    return f"operator:{digest}"


def _window_floor(now_utc: datetime) -> datetime:
    epoch = int(now_utc.timestamp())
    floored = epoch - (epoch % RATE_LIMIT_WINDOW_SECONDS)
    return datetime.fromtimestamp(floored, tz=timezone.utc)


def prune_expired_buckets(
    conn,
    *,
    now_utc: datetime | None = None,
    retention_seconds: int = RATE_LIMIT_RETENTION_SECONDS,
    batch_limit: int = 100,
) -> int:
    """Delete a bounded batch of expired buckets without locking active rows."""
    current = now_utc or datetime.now(timezone.utc)
    expire_before = current - timedelta(seconds=retention_seconds)
    result = conn.execute(
        _PRUNE_BUCKETS_SQL,
        {"expire_before": expire_before, "batch_limit": batch_limit},
    )
    return int(result.rowcount or 0)


def _check_memory_rate_limit(
    bucket_key: str,
    max_requests: int,
    now_mono: float | None = None,
) -> None:
    now = now_mono if now_mono is not None else time.monotonic()
    bucket = _RATE_BUCKETS[bucket_key]
    while bucket and (now - bucket[0]) > RATE_LIMIT_WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= max_requests:
        retry_after = max(1, math.ceil(RATE_LIMIT_WINDOW_SECONDS - (now - bucket[0])))
        raise AppError(
            message="Rate limit exceeded for mutating operations. Please retry shortly.",
            code="RATE_LIMIT_EXCEEDED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details={"retry_after_seconds": retry_after},
        )
    bucket.append(now)


def _check_db_rate_limit(bucket_key: str, max_requests: int, now_utc: datetime) -> None:
    curr_window = _window_floor(now_utc)
    prev_window = curr_window - timedelta(seconds=RATE_LIMIT_WINDOW_SECONDS)
    elapsed_in_curr = max(0.0, (now_utc - curr_window).total_seconds())
    prev_weight = max(0.0, (RATE_LIMIT_WINDOW_SECONDS - elapsed_in_curr) / RATE_LIMIT_WINDOW_SECONDS)

    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(_SEED_BUCKET_SQL, {"bucket_key": bucket_key, "curr_window": curr_window})
        row = conn.execute(_LOCK_BUCKET_SQL, {"bucket_key": bucket_key}).mappings().one()

        db_curr_ws: datetime = row["window_start"]
        db_curr_cnt: int = int(row["request_count"])
        db_prev_ws: datetime | None = row["prev_window_start"]
        db_prev_cnt: int = int(row["prev_count"])

        if db_curr_ws == curr_window:
            new_curr_cnt = db_curr_cnt
            new_prev_ws = db_prev_ws
            new_prev_cnt = db_prev_cnt
        elif db_curr_ws == prev_window:
            new_curr_cnt = 0
            new_prev_ws = db_curr_ws
            new_prev_cnt = db_curr_cnt
        else:
            new_curr_cnt = 0
            new_prev_ws = None
            new_prev_cnt = 0

        weighted_prev = new_prev_cnt * prev_weight if new_prev_ws == prev_window else 0.0
        effective_count = new_curr_cnt + weighted_prev

        if effective_count + 1.0 > float(max_requests):
            if new_prev_cnt > 0 and new_prev_ws == prev_window:
                # Approximate seconds until weighted previous count decays enough for 1 slot
                needed_prev_weight = max(0.0, (max_requests - 1 - new_curr_cnt) / new_prev_cnt)
                target_elapsed = RATE_LIMIT_WINDOW_SECONDS * (1.0 - needed_prev_weight)
                retry_after = max(1, math.ceil(target_elapsed - elapsed_in_curr))
            else:
                retry_after = max(1, math.ceil(RATE_LIMIT_WINDOW_SECONDS - elapsed_in_curr))
            raise AppError(
                message="Rate limit exceeded for mutating operations. Please retry shortly.",
                code="RATE_LIMIT_EXCEEDED",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                details={"retry_after_seconds": retry_after},
            )

        conn.execute(
            _UPDATE_BUCKET_SQL,
            {
                "bucket_key": bucket_key,
                "curr_window": curr_window,
                "curr_count": new_curr_cnt + 1,
                "prev_window": new_prev_ws,
                "prev_count": new_prev_cnt,
            },
        )

        # Opportunistic bounded cleanup (~5% of allowed mutations)
        if random.random() < 0.05:
            prune_expired_buckets(conn, now_utc=now_utc)


def enforce_rate_limit(
    request: Request,
    *,
    now_utc: datetime | None = None,
) -> None:
    """Apply shared PostgreSQL sliding-window rate limiting (fail-closed in production)."""
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return

    client_ip = resolve_client_ip(
        request,
        trust_proxy=settings.trust_proxy_headers,
        is_vercel=settings.is_vercel,
    )
    route_group, max_requests = classify_route_group(request.url.path)
    bucket_key = hash_bucket_key(route_group, client_ip)
    current_utc = now_utc or datetime.now(timezone.utc)

    try:
        _check_db_rate_limit(bucket_key, max_requests, current_utc)
    except AppError:
        raise
    except SQLAlchemyError as exc:
        logger.error(
            "Shared rate-limit store unavailable",
            extra={"error_type": type(exc).__name__, "route_group": route_group, "app_env": settings.app_env},
        )
        if settings.app_env == "production":
            raise AppError(
                message="Shared rate-limit store is temporarily unavailable; mutating operations are paused.",
                code="RATE_LIMIT_UNAVAILABLE",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc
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
            "actor": get_operator_fingerprint(x_api_key),
        }
    return {
        "mode": "public_viewer",
        "authenticated": False,
        "mutations_configured": configured,
        "actor": None,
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
