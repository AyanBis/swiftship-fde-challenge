"""Proportionate access control and sliding-window rate limiting for mutating endpoints."""

import hmac
import time
from collections import defaultdict, deque

from fastapi import Header, Request, status

from app.core.config import get_settings
from app.core.exceptions import AppError

_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
RATE_LIMIT_WINDOW_SECONDS = 60
RATE_LIMIT_MAX_MUTATIONS = 60


def require_mutation_access(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Enforce ADMIN_API_KEY (fail-closed in production) and apply per-client rate limiting."""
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

    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = _RATE_BUCKETS[client_ip]
    while bucket and (now - bucket[0]) > RATE_LIMIT_WINDOW_SECONDS:
        bucket.popleft()

    if len(bucket) >= RATE_LIMIT_MAX_MUTATIONS:
        raise AppError(
            message="Rate limit exceeded for mutating operations. Please retry shortly.",
            code="RATE_LIMIT_EXCEEDED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    bucket.append(now)
