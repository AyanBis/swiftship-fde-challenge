"""Canonical logistics models: orders, tracking events, and carrier invoices."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class Order(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Canonical ERP shipment order."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "customer_tier IN ('ENTERPRISE', 'STANDARD')",
            name="valid_order_customer_tier",
        ),
        CheckConstraint(
            "order_status IN ('CREATED', 'DISPATCHED', 'DELIVERED', 'CANCELLED')",
            name="valid_order_status",
        ),
        CheckConstraint("weight_kg > 0", name="positive_weight_kg"),
        CheckConstraint(
            "expected_shipping_cost >= 0",
            name="non_negative_expected_cost",
        ),
        Index("ix_orders_carrier_code", "carrier_code"),
        Index("ix_orders_customer_tier", "customer_tier"),
        Index("ix_orders_order_status", "order_status"),
        Index("ix_orders_promised_delivery_at", "promised_delivery_at"),
    )

    raw_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("raw_records.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_order_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    tracking_number: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)

    carrier_code: Mapped[str] = mapped_column(String(32), nullable=False)
    customer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    service_level: Mapped[str] = mapped_column(String(32), nullable=False)
    order_status: Mapped[str] = mapped_column(String(32), nullable=False)

    origin_code: Mapped[str] = mapped_column(String(16), nullable=False)
    destination_code: Mapped[str] = mapped_column(String(16), nullable=False)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    expected_shipping_cost: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    original_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    original_expected_cost: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0.0000")
    )
    fx_rate_used: Mapped[Decimal] = mapped_column(
        Numeric(14, 6), nullable=False, default=Decimal("1.000000")
    )
    fx_effective_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    fx_source: Mapped[str | None] = mapped_column(String(64), nullable=True)

    promised_delivery_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    tracking_events: Mapped[list["TrackingEvent"]] = relationship(back_populates="order")
    invoices: Mapped[list["Invoice"]] = relationship(back_populates="order")


class TrackingEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Normalized carrier tracking event with DB-enforced (carrier_code, source_event_id) idempotency."""

    __tablename__ = "tracking_events"
    __table_args__ = (
        UniqueConstraint(
            "carrier_code",
            "source_event_id",
            name="uq_tracking_events_carrier_source_event",
        ),
        Index("ix_tracking_events_order_id", "order_id"),
        Index("ix_tracking_events_tracking_number", "tracking_number"),
        Index("ix_tracking_events_event_timestamp", "event_timestamp"),
    )

    raw_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("raw_records.id", ondelete="RESTRICT"),
        nullable=False,
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
    )

    carrier_code: Mapped[str] = mapped_column(String(32), nullable=False)
    source_event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    tracking_number: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)

    event_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    location_code: Mapped[str | None] = mapped_column(String(32), nullable=True)

    is_late_arrival: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_out_of_order: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    order: Mapped[Order | None] = relationship(back_populates="tracking_events")


class Invoice(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Normalized carrier billing record with DB-enforced (carrier_code, source_invoice_id) idempotency."""

    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint(
            "carrier_code",
            "source_invoice_id",
            name="uq_invoices_carrier_source_invoice",
        ),
        CheckConstraint(
            "billing_status IN ('PENDING', 'MATCHED', 'DISPUTED', 'APPROVED', 'VOID')",
            name="valid_billing_status",
        ),
        CheckConstraint("billed_amount >= 0", name="non_negative_billed_amount"),
        Index("ix_invoices_order_id", "order_id"),
        Index("ix_invoices_invoice_number", "invoice_number"),
        Index("ix_invoices_tracking_number", "tracking_number"),
        Index("ix_invoices_billing_status", "billing_status"),
    )

    raw_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("raw_records.id", ondelete="RESTRICT"),
        nullable=False,
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
    )

    carrier_code: Mapped[str] = mapped_column(String(32), nullable=False)
    source_invoice_id: Mapped[str] = mapped_column(String(128), nullable=False)
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False)
    tracking_number: Mapped[str] = mapped_column(String(64), nullable=False)
    source_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    billed_amount: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    base_charge: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    fuel_surcharge: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0.0000")
    )
    accessorial_charge: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0.0000")
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    original_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    original_billed_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0.0000")
    )
    fx_rate_used: Mapped[Decimal] = mapped_column(
        Numeric(14, 6), nullable=False, default=Decimal("1.000000")
    )
    fx_effective_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    fx_source: Mapped[str | None] = mapped_column(String(64), nullable=True)

    invoice_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    billing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")

    order: Mapped[Order | None] = relationship(back_populates="invoices")
