"""Authentication mode inspection endpoint (never exposes secrets)."""

from fastapi import APIRouter, Header

from app.core.security import get_auth_status_payload

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.get("/status")
def auth_status(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> dict[str, object]:
    """Return whether the caller is in public_viewer or operator mode."""
    return get_auth_status_payload(x_api_key)
