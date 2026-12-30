"""Pydantic schemas for SWIFTSHIP Phase 3 reconciliation & exception endpoints."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ReconciliationRunRequest(BaseModel):
    reference_time: datetime | None = None
    batch_id: uuid.UUID | None = None


class ReconciliationRunItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    reference_time: datetime
    batch_id: uuid.UUID | None = None
    orders_evaluated: int
    invoices_evaluated: int
    tracking_events_evaluated: int
    exceptions_created: int
    exceptions_existing: int
    total_exposure_usd: str
    processing_duration_ms: int | None = None
    summary_json: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime
    completed_at: datetime | None = None


class PaginatedRunsResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ReconciliationRunItem]


class CategoryBreakdownItem(BaseModel):
    category: str
    exception_count: int
    exposure_usd: str


class CarrierBreakdownItem(BaseModel):
    carrier_code: str
    exception_count: int
    exposure_usd: str


class TierBreakdownItem(BaseModel):
    customer_tier: str
    exception_count: int
    exposure_usd: str


class TopActionRecommendation(BaseModel):
    rank: int
    action_category: str
    recommended_fix: str
    value_type: Literal["POTENTIAL_RECOVERY", "FUTURE_SAVINGS"]
    carriers: list[str]
    affected_records: int
    amount_usd: str
    calculation_explanation: str


class ReconciliationSummaryResponse(BaseModel):
    currency: str
    total_orders: int = 0
    total_exceptions: int
    sla_breach_count: int = 0
    sla_breach_rate_pct: str = "0.00"
    overcharges_count: int = 0
    quarantined_open: int = 0
    total_exposure_usd: str
    observation_window: dict[str, Any] = Field(default_factory=dict)
    financial_distinction: dict[str, Any] = Field(default_factory=dict)
    by_category: list[CategoryBreakdownItem]
    by_carrier: list[CarrierBreakdownItem]
    by_customer_tier: list[TierBreakdownItem]
    by_impact_type: dict[str, str]
    top_three_actions: list[TopActionRecommendation]


class FinancialImpactItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    impact_key: str
    impact_type: str
    currency: str
    expected_amount: str
    actual_amount: str
    exposure_amount: str
    settlement_status: str
    calculation_notes: str


class ExceptionListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    exception_key: str
    exception_category: str
    exception_code: str
    severity: str
    status: str
    carrier_code: str | None = None
    customer_tier: str | None = None
    order_id: uuid.UUID | None = None
    invoice_id: uuid.UUID | None = None
    tracking_event_id: uuid.UUID | None = None
    summary: str
    evidence_json: dict[str, Any] = Field(default_factory=dict)
    detected_at: datetime
    resolved_at: datetime | None = None
    financial_impacts: list[FinancialImpactItem] = Field(default_factory=list)


class PaginatedExceptionsResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ExceptionListItem]


class ExceptionDetailResponse(ExceptionListItem):
    order_snapshot: dict[str, Any] | None = None
    invoice_snapshots: list[dict[str, Any]] = Field(default_factory=list)
    tracking_snapshots: list[dict[str, Any]] = Field(default_factory=list)
    policy_snapshot: dict[str, Any] | None = None
    why_raised: str = ""
    recommended_action: str = ""


class AuditLogItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    entity_type: str
    entity_id: str
    action: str
    actor: str
    previous_state: dict[str, Any] | None = None
    new_state: dict[str, Any] | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime


class PaginatedAuditLogsResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AuditLogItem]


class ExceptionStatusUpdateRequest(BaseModel):
    status: Literal["OPEN", "INVESTIGATING", "DISPUTE_READY", "RESOLVED", "ESCALATED"]
    actor: str = Field(default="operator", min_length=1, max_length=128)
    notes: str | None = Field(default=None, max_length=1000)
