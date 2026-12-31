"""Reconciliation exception, financial impact, and audit log models."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class ReconciliationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tracks deterministic reconciliation execution runs and summary metrics."""

    __tablename__ = "reconciliation_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('RUNNING', 'COMPLETED', 'COMPLETED_WITH_ERRORS', 'FAILED')",
            name="valid_reconciliation_run_status",
        ),
        Index("ix_reconciliation_runs_status", "status"),
        Index("ix_reconciliation_runs_started_at", "started_at"),
    )

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="RUNNING")
    reference_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingestion_batches.id", ondelete="SET NULL"),
        nullable=True,
    )
    orders_evaluated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    invoices_evaluated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tracking_events_evaluated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exceptions_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exceptions_existing: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_exposure_usd: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0.0000")
    )
    processing_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReconciliationException(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Classified operational or billing discrepancy detected during reconciliation."""

    __tablename__ = "exceptions"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('CRITICAL', 'HIGH', 'MEDIUM', 'LOW')",
            name="valid_exception_severity",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'INVESTIGATING', 'DISPUTE_READY', 'RESOLVED', 'ESCALATED', 'IN_REVIEW', 'DISPUTED', 'DISMISSED')",
            name="valid_exception_status",
        ),
        CheckConstraint(
            "exception_category IN ('SLA_BREACH', 'BILLING_OVERCHARGE', 'STALLED_SHIPMENT', 'ORPHAN_OR_CONFLICT')",
            name="valid_exception_category",
        ),
        Index("ix_exceptions_exception_code", "exception_code"),
        Index("ix_exceptions_exception_category", "exception_category"),
        Index("ix_exceptions_carrier_code", "carrier_code"),
        Index("ix_exceptions_severity", "severity"),
        Index("ix_exceptions_status", "status"),
        Index("ix_exceptions_order_id", "order_id"),
        Index("ix_exceptions_invoice_id", "invoice_id"),
        Index("ix_exceptions_detected_at", "detected_at"),
        Index("ix_exceptions_carrier_detected", "carrier_code", "detected_at"),
        Index("ix_exceptions_status_detected", "status", "detected_at"),
    )

    exception_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    exception_category: Mapped[str] = mapped_column(String(32), nullable=False)
    exception_code: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN")

    carrier_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    customer_tier: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reconciliation_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reconciliation_runs.id", ondelete="SET NULL"),
        nullable=True,
    )

    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
    )
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("invoices.id", ondelete="SET NULL"),
        nullable=True,
    )
    tracking_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tracking_events.id", ondelete="SET NULL"),
        nullable=True,
    )
    policy_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("carrier_policies.id", ondelete="SET NULL"),
        nullable=True,
    )

    summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    financial_impacts: Mapped[list["FinancialImpact"]] = relationship(
        back_populates="exception",
        cascade="all, delete-orphan",
    )


class FinancialImpact(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Exact Decimal financial exposure linked to a reconciliation exception."""

    __tablename__ = "financial_impacts"
    __table_args__ = (
        CheckConstraint(
            "impact_type IN ('OVERCHARGE_EXPOSURE', 'SLA_PENALTY_EXPOSURE', 'INVALID_BILLING_EXPOSURE', 'DUPLICATE_BILLING_EXPOSURE', 'POTENTIAL_RECOVERY')",
            name="valid_impact_type",
        ),
        CheckConstraint(
            "settlement_status IN ('UNSETTLED', 'DISPUTED', 'RECOVERED', 'WRITTEN_OFF')",
            name="valid_settlement_status",
        ),
        Index("ix_financial_impacts_exception_id", "exception_id"),
        Index("ix_financial_impacts_impact_type", "impact_type"),
        Index("ix_financial_impacts_settlement_status", "settlement_status"),
    )

    impact_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    exception_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("exceptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
    )
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("invoices.id", ondelete="SET NULL"),
        nullable=True,
    )
    policy_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("carrier_policies.id", ondelete="SET NULL"),
        nullable=True,
    )

    impact_type: Mapped[str] = mapped_column(String(32), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    expected_amount: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    actual_amount: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    exposure_amount: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    settlement_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="UNSETTLED"
    )
    calculation_notes: Mapped[str] = mapped_column(Text, nullable=False)

    exception: Mapped[ReconciliationException] = relationship(
        back_populates="financial_impacts"
    )


class AuditLog(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Append-only audit trail for ingestion, state transitions, and financial adjustments."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_entity", "entity_type", "entity_id"),
        Index("ix_audit_logs_action", "action"),
        Index("ix_audit_logs_occurred_at", "occurred_at"),
    )

    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    previous_state: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    new_state: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
