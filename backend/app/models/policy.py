"""Carrier contract and illustrative demo policy models."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class CarrierPolicy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Configurable carrier rate, invoice tolerance, and SLA penalty policy.

    Note: Records seeded with is_illustrative_demo=True represent illustrative
    demo assumptions rather than actual SwiftShip carrier contracts.
    """

    __tablename__ = "carrier_policies"
    __table_args__ = (
        UniqueConstraint(
            "carrier_code",
            "customer_tier",
            "service_level",
            "effective_from",
            name="uq_carrier_policies_scope_effective",
        ),
        CheckConstraint(
            "customer_tier IN ('ENTERPRISE', 'STANDARD')",
            name="valid_customer_tier",
        ),
        CheckConstraint("base_rate >= 0", name="non_negative_base_rate"),
        CheckConstraint("sla_delivery_hours > 0", name="positive_sla_hours"),
        Index("ix_carrier_policies_lookup", "carrier_code", "customer_tier", "service_level"),
    )

    carrier_code: Mapped[str] = mapped_column(String(32), nullable=False)
    customer_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    service_level: Mapped[str] = mapped_column(String(32), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")

    base_rate: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    rate_per_kg: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    fuel_surcharge_pct: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    invoice_tolerance_abs: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    invoice_tolerance_pct: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)

    sla_delivery_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    sla_penalty_amount: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)

    is_illustrative_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class FxRate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Explicit FX rate table for deterministic Decimal currency normalization to USD."""

    __tablename__ = "fx_rates"
    __table_args__ = (
        UniqueConstraint(
            "base_currency",
            "quote_currency",
            "effective_date",
            name="uq_fx_rates_pair_effective",
        ),
        CheckConstraint("rate_to_usd > 0", name="positive_fx_rate"),
        Index("ix_fx_rates_base_currency", "base_currency"),
    )

    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    quote_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    rate_to_usd: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False)
    effective_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    is_illustrative_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
