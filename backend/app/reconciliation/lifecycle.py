"""Exception lifecycle state-transition validation and audit logging."""

from datetime import datetime, timezone

from fastapi import status
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.reconciliation import AuditLog, ReconciliationException

VALID_TRANSITIONS: dict[str, set[str]] = {
    "OPEN": {"INVESTIGATING", "DISPUTE_READY", "ESCALATED", "RESOLVED"},
    "INVESTIGATING": {"DISPUTE_READY", "ESCALATED", "RESOLVED"},
    "DISPUTE_READY": {"INVESTIGATING", "ESCALATED", "RESOLVED"},
    "ESCALATED": {"INVESTIGATING", "DISPUTE_READY", "RESOLVED"},
    "RESOLVED": set(),
    "IN_REVIEW": {"DISPUTE_READY", "ESCALATED", "RESOLVED"},
    "DISPUTED": {"RESOLVED", "ESCALATED"},
    "DISMISSED": set(),
}


def transition_exception_status(
    session: Session,
    *,
    exc: ReconciliationException,
    new_status: str,
    actor: str = "operator",
    notes: str | None = None,
) -> ReconciliationException:
    """Validate and apply an exception status transition with immutable audit logging."""
    allowed = VALID_TRANSITIONS.get(exc.status, set())
    if new_status not in allowed:
        raise AppError(
            message=f"Invalid exception transition from '{exc.status}' to '{new_status}'.",
            code="INVALID_STATE_TRANSITION",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    now = datetime.now(timezone.utc)
    prev_status = exc.status
    exc.status = new_status
    if new_status == "RESOLVED":
        exc.resolved_at = now

    session.add(
        AuditLog(
            entity_type="reconciliation_exception",
            entity_id=str(exc.id),
            action="EXCEPTION_STATUS_TRANSITION",
            actor=actor,
            previous_state={"status": prev_status},
            new_state={"status": new_status},
            metadata_json={"notes": notes} if notes else {},
            occurred_at=now,
        )
    )
    session.flush()
    return exc
