"""FastAPI routes for Phase 3 reconciliation execution, intelligence, and exception lifecycle."""

import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppError
from app.core.security import require_mutation_access
from app.database.session import get_db
from app.models.logistics import Invoice, Order, TrackingEvent
from app.models.policy import CarrierPolicy
from app.models.reconciliation import (
    AuditLog,
    FinancialImpact,
    ReconciliationException,
    ReconciliationRun,
)
from app.reconciliation.diagnosis import (
    ExceptionDiagnosisResponse,
    generate_exception_diagnosis,
)
from app.reconciliation.engine import run_reconciliation
from app.reconciliation.intelligence import build_financial_summary
from app.reconciliation.lifecycle import transition_exception_status
from app.schemas.reconciliation import (
    AuditLogItem,
    ExceptionDetailResponse,
    ExceptionListItem,
    ExceptionStatusUpdateRequest,
    FinancialImpactItem,
    PaginatedAuditLogsResponse,
    PaginatedExceptionsResponse,
    PaginatedRunsResponse,
    ReconciliationRunItem,
    ReconciliationRunRequest,
    ReconciliationSummaryResponse,
)

router = APIRouter(prefix="/reconciliation", tags=["Reconciliation"])


def _serialize_run(run: ReconciliationRun) -> ReconciliationRunItem:
    return ReconciliationRunItem(
        id=run.id,
        status=run.status,
        reference_time=run.reference_time,
        batch_id=run.batch_id,
        orders_evaluated=run.orders_evaluated,
        invoices_evaluated=run.invoices_evaluated,
        tracking_events_evaluated=run.tracking_events_evaluated,
        exceptions_created=run.exceptions_created,
        exceptions_existing=run.exceptions_existing,
        total_exposure_usd=str(run.total_exposure_usd),
        processing_duration_ms=run.processing_duration_ms,
        summary_json=run.summary_json,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


def _serialize_exception(
    exc: ReconciliationException,
    *,
    include_evidence: bool = True,
) -> ExceptionListItem:
    return ExceptionListItem(
        id=exc.id,
        exception_key=exc.exception_key,
        exception_category=exc.exception_category,
        exception_code=exc.exception_code,
        severity=exc.severity,
        status=exc.status,
        carrier_code=exc.carrier_code,
        customer_tier=exc.customer_tier,
        order_id=exc.order_id,
        invoice_id=exc.invoice_id,
        tracking_event_id=exc.tracking_event_id,
        summary=exc.summary,
        evidence_json=exc.evidence_json if include_evidence else {},
        detected_at=exc.detected_at,
        resolved_at=exc.resolved_at,
        financial_impacts=[
            FinancialImpactItem(
                id=imp.id,
                impact_key=imp.impact_key,
                impact_type=imp.impact_type,
                currency=imp.currency,
                expected_amount=str(imp.expected_amount),
                actual_amount=str(imp.actual_amount),
                exposure_amount=str(imp.exposure_amount),
                settlement_status=imp.settlement_status,
                calculation_notes=imp.calculation_notes,
            )
            for imp in exc.financial_impacts
        ],
    )


@router.post(
    "/run",
    response_model=ReconciliationRunItem,
    status_code=status.HTTP_200_OK,
    summary="Execute deterministic reconciliation against canonical records",
)
def trigger_reconciliation_run(
    payload: ReconciliationRunRequest | None = None,
    _: None = Depends(require_mutation_access),
    db: Session = Depends(get_db),
) -> ReconciliationRunItem:
    req = payload or ReconciliationRunRequest()
    run = run_reconciliation(
        db,
        reference_time=req.reference_time,
        batch_id=req.batch_id,
    )
    db.commit()
    db.refresh(run)
    return _serialize_run(run)


@router.get(
    "/runs",
    response_model=PaginatedRunsResponse,
    summary="List reconciliation run history",
)
def list_reconciliation_runs(
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedRunsResponse:
    total = db.scalar(select(func.count(ReconciliationRun.id))) or 0
    rows = db.scalars(
        select(ReconciliationRun)
        .order_by(ReconciliationRun.started_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return PaginatedRunsResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[_serialize_run(r) for r in rows],
    )


@router.get(
    "/runs/{run_id}",
    response_model=ReconciliationRunItem,
    summary="Get reconciliation run detail",
)
def get_reconciliation_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ReconciliationRunItem:
    run = db.get(ReconciliationRun, run_id)
    if run is None:
        raise AppError(
            message=f"Reconciliation run '{run_id}' not found.",
            code="RUN_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return _serialize_run(run)


@router.get(
    "/summary",
    response_model=ReconciliationSummaryResponse,
    summary="Get server-computed financial exposure breakdown and top 3 corrective actions",
)
def get_reconciliation_summary(
    db: Session = Depends(get_db),
) -> ReconciliationSummaryResponse:
    summary = build_financial_summary(db)
    return ReconciliationSummaryResponse(**summary)


@router.get(
    "/exceptions",
    response_model=PaginatedExceptionsResponse,
    summary="List reconciliation exceptions with filters and pagination",
)
def list_reconciliation_exceptions(
    exception_category: str | None = Query(default=None),
    exception_code: str | None = Query(default=None),
    carrier_code: str | None = Query(default=None),
    customer_tier: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    exc_status: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, description="Case-insensitive search across key, code, and summary"),
    sort_by: Literal["detected_at", "exposure_desc", "exposure_asc"] = Query(default="detected_at"),
    include_evidence: bool = Query(default=False, description="Include full evidence_json in list response"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedExceptionsResponse:
    stmt = select(ReconciliationException).options(
        selectinload(ReconciliationException.financial_impacts)
    )
    count_stmt = select(func.count(ReconciliationException.id))

    for col, val in (
        (ReconciliationException.exception_category, exception_category),
        (ReconciliationException.exception_code, exception_code),
        (ReconciliationException.carrier_code, carrier_code),
        (ReconciliationException.customer_tier, customer_tier),
        (ReconciliationException.severity, severity),
        (ReconciliationException.status, exc_status),
    ):
        if val:
            stmt = stmt.where(col == val)
            count_stmt = count_stmt.where(col == val)

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        search_cond = or_(
            ReconciliationException.exception_key.ilike(pattern),
            ReconciliationException.exception_code.ilike(pattern),
            ReconciliationException.summary.ilike(pattern),
        )
        stmt = stmt.where(search_cond)
        count_stmt = count_stmt.where(search_cond)

    total = db.scalar(count_stmt) or 0

    if sort_by in ("exposure_desc", "exposure_asc"):
        exposure_subq = (
            select(
                FinancialImpact.exception_id,
                func.coalesce(func.sum(FinancialImpact.exposure_amount), Decimal("0.0000")).label(
                    "total_exposure"
                ),
            )
            .group_by(FinancialImpact.exception_id)
            .subquery()
        )
        exp_col = func.coalesce(exposure_subq.c.total_exposure, Decimal("0.0000"))
        order_expr = exp_col.desc() if sort_by == "exposure_desc" else exp_col.asc()
        stmt = stmt.outerjoin(
            exposure_subq,
            exposure_subq.c.exception_id == ReconciliationException.id,
        ).order_by(
            order_expr,
            ReconciliationException.detected_at.desc(),
            ReconciliationException.id.asc(),
        )
    else:
        stmt = stmt.order_by(
            ReconciliationException.detected_at.desc(),
            ReconciliationException.id.asc(),
        )

    rows = db.scalars(stmt.limit(limit).offset(offset)).all()

    return PaginatedExceptionsResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[_serialize_exception(r, include_evidence=include_evidence) for r in rows],
    )


@router.get(
    "/exceptions/{exception_id}",
    response_model=ExceptionDetailResponse,
    summary="Get exception detail with linked ERP, tracking, and invoice records",
)
def get_reconciliation_exception(
    exception_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ExceptionDetailResponse:
    exc = db.scalar(
        select(ReconciliationException)
        .options(selectinload(ReconciliationException.financial_impacts))
        .where(ReconciliationException.id == exception_id)
    )
    if exc is None:
        raise AppError(
            message=f"Exception '{exception_id}' not found.",
            code="EXCEPTION_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    order_snap = None
    policy_snap = None
    invoice_snaps: list[dict] = []
    tracking_snaps: list[dict] = []

    if exc.policy_id is not None:
        policy = db.get(CarrierPolicy, exc.policy_id)
        if policy is not None:
            policy_snap = {
                "id": str(policy.id),
                "carrier_code": policy.carrier_code,
                "customer_tier": policy.customer_tier,
                "service_level": policy.service_level,
                "base_rate": str(policy.base_rate),
                "rate_per_kg": str(policy.rate_per_kg),
                "fuel_surcharge_pct": str(policy.fuel_surcharge_pct),
                "invoice_tolerance_abs": str(policy.invoice_tolerance_abs),
                "invoice_tolerance_pct": str(policy.invoice_tolerance_pct),
                "sla_delivery_hours": policy.sla_delivery_hours,
                "sla_penalty_amount": str(policy.sla_penalty_amount),
                "is_illustrative_demo": policy.is_illustrative_demo,
            }

    if exc.order_id is not None:
        order = db.get(Order, exc.order_id)
        if order is not None:
            order_snap = {
                "id": str(order.id),
                "source_order_id": order.source_order_id,
                "tracking_number": order.tracking_number,
                "carrier_code": order.carrier_code,
                "customer_tier": order.customer_tier,
                "order_status": order.order_status,
                "weight_kg": str(order.weight_kg),
                "expected_shipping_cost": str(order.expected_shipping_cost),
                "promised_delivery_at": order.promised_delivery_at.isoformat(),
                "delivered_at": order.delivered_at.isoformat() if order.delivered_at else None,
            }
        invs = db.scalars(
            select(Invoice).where(Invoice.order_id == exc.order_id)
        ).all()
        evts = db.scalars(
            select(TrackingEvent)
            .where(TrackingEvent.order_id == exc.order_id)
            .order_by(TrackingEvent.event_timestamp.asc())
        ).all()
    else:
        invs = (
            [db.get(Invoice, exc.invoice_id)] if exc.invoice_id else []
        )
        evts = (
            [db.get(TrackingEvent, exc.tracking_event_id)]
            if exc.tracking_event_id
            else []
        )

    for inv in invs:
        if inv is None:
            continue
        invoice_snaps.append(
            {
                "id": str(inv.id),
                "source_invoice_id": inv.source_invoice_id,
                "invoice_number": inv.invoice_number,
                "carrier_code": inv.carrier_code,
                "billed_amount_usd": str(inv.billed_amount),
                "original_amount": str(inv.original_billed_amount),
                "original_currency": inv.original_currency,
                "fx_rate_used": str(inv.fx_rate_used),
                "invoice_date": inv.invoice_date.isoformat(),
            }
        )

    for evt in evts:
        if evt is None:
            continue
        tracking_snaps.append(
            {
                "id": str(evt.id),
                "source_event_id": evt.source_event_id,
                "carrier_code": evt.carrier_code,
                "tracking_number": evt.tracking_number,
                "event_type": evt.event_type,
                "event_timestamp": evt.event_timestamp.isoformat(),
                "received_at": evt.received_at.isoformat(),
            }
        )

    recommended_map = {
        "SLA_BREACH": "Escalate carrier transit performance and review SLA penalty eligibility under applicable policy.",
        "BILLING_OVERCHARGE": "Place disputed invoice on AP hold and issue carrier dispute notice with contracted rate evidence.",
        "STALLED_SHIPMENT": "Initiate carrier hub trace immediately and send proactive status update to customer.",
        "ORPHAN_OR_CONFLICT": "Hold settlement and verify source order/tracking identifiers with ERP and carrier operations.",
    }
    base = _serialize_exception(exc)
    return ExceptionDetailResponse(
        **base.model_dump(),
        order_snapshot=order_snap,
        invoice_snapshots=invoice_snaps,
        tracking_snapshots=tracking_snaps,
        policy_snapshot=policy_snap,
        why_raised=exc.summary,
        recommended_action=recommended_map.get(
            exc.exception_category,
            "Review underlying ERP, tracking, and invoice evidence.",
        ),
    )


@router.post(
    "/exceptions/{exception_id}/diagnose",
    response_model=ExceptionDiagnosisResponse,
    summary="Generate grounded LLM or deterministic fallback diagnosis for an exception",
)
def diagnose_reconciliation_exception(
    exception_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ExceptionDiagnosisResponse:
    detail = get_reconciliation_exception(exception_id, db)
    return generate_exception_diagnosis(detail.model_dump())


@router.patch(
    "/exceptions/{exception_id}/status",
    response_model=ExceptionListItem,
    summary="Transition an exception status with audit logging",
)
def update_exception_status(
    exception_id: uuid.UUID,
    payload: ExceptionStatusUpdateRequest,
    _: None = Depends(require_mutation_access),
    db: Session = Depends(get_db),
) -> ExceptionListItem:
    exc = db.scalar(
        select(ReconciliationException)
        .options(selectinload(ReconciliationException.financial_impacts))
        .where(ReconciliationException.id == exception_id)
        .with_for_update(of=ReconciliationException)
    )
    if exc is None:
        raise AppError(
            message=f"Exception '{exception_id}' not found.",
            code="EXCEPTION_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    transition_exception_status(
        db,
        exc=exc,
        new_status=payload.status,
        actor=payload.actor,
        notes=payload.notes,
    )
    db.commit()
    db.refresh(exc)
    return _serialize_exception(exc)


@router.get(
    "/audit-logs",
    response_model=PaginatedAuditLogsResponse,
    summary="List immutable audit log entries",
)
def list_audit_logs(
    entity_type: str | None = Query(default=None),
    entity_id: str | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedAuditLogsResponse:
    stmt = select(AuditLog)
    count_stmt = select(func.count(AuditLog.id))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
        count_stmt = count_stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
        count_stmt = count_stmt.where(AuditLog.entity_id == entity_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
        count_stmt = count_stmt.where(AuditLog.action == action)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(AuditLog.occurred_at.desc()).limit(limit).offset(offset)
    ).all()
    return PaginatedAuditLogsResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[AuditLogItem.model_validate(r) for r in rows],
    )
