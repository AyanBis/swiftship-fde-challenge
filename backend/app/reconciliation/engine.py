"""Reconciliation run orchestrator executing all four evaluators idempotently."""

import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.logistics import Invoice, Order, TrackingEvent
from app.models.policy import CarrierPolicy
from app.models.reconciliation import (
    AuditLog,
    FinancialImpact,
    ReconciliationException,
    ReconciliationRun,
)
from app.reconciliation.evaluators import (
    DetectedException,
    evaluate_billing_for_order,
    evaluate_orphans_and_conflicts,
    evaluate_sla_breach,
    evaluate_stalled_shipment,
)
from app.reconciliation.intelligence import build_financial_summary
from app.reconciliation.matching import (
    build_order_invoice_index,
    build_order_tracking_index,
)


def run_reconciliation(
    session: Session,
    *,
    reference_time: datetime | None = None,
    batch_id: uuid.UUID | None = None,
) -> ReconciliationRun:
    """Execute deterministic reconciliation over persisted canonical records."""
    started_perf = time.perf_counter()
    started_at = datetime.now(timezone.utc)
    ref_time = (
        reference_time.astimezone(timezone.utc)
        if reference_time is not None
        else started_at
    )

    run = ReconciliationRun(
        status="RUNNING",
        reference_time=ref_time,
        batch_id=batch_id,
        started_at=started_at,
    )
    session.add(run)
    session.flush()

    orders = list(session.scalars(select(Order)).all())
    events = list(session.scalars(select(TrackingEvent)).all())
    invoices = list(session.scalars(select(Invoice)).all())
    policies = {
        (p.carrier_code, p.customer_tier): p
        for p in session.scalars(select(CarrierPolicy)).all()
    }

    events_by_order, orphan_events = build_order_tracking_index(orders, events)
    invoices_by_order, orphan_invoices = build_order_invoice_index(orders, invoices)

    detected: list[DetectedException] = []
    for order in orders:
        ord_events = events_by_order.get(order.id, [])
        ord_invoices = invoices_by_order.get(order.id, [])

        sla_exc = evaluate_sla_breach(order, ord_events, policies, ref_time)
        if sla_exc is not None:
            detected.append(sla_exc)

        detected.extend(evaluate_billing_for_order(order, ord_invoices, policies))

        stalled_exc = evaluate_stalled_shipment(order, ord_events, ref_time)
        if stalled_exc is not None:
            detected.append(stalled_exc)

    detected.extend(
        evaluate_orphans_and_conflicts(
            orders, events_by_order, orphan_events, orphan_invoices
        )
    )

    created_count = 0
    existing_count = 0

    for item in detected:
        existing_exc = session.scalar(
            select(ReconciliationException).where(
                ReconciliationException.exception_key == item.exception_key
            )
        )
        if existing_exc is not None:
            existing_count += 1
            continue

        with session.begin_nested():
            exc_row = ReconciliationException(
                exception_key=item.exception_key,
                exception_category=item.exception_category,
                exception_code=item.exception_code,
                severity=item.severity,
                status="OPEN",
                carrier_code=item.carrier_code,
                customer_tier=item.customer_tier,
                reconciliation_run_id=run.id,
                order_id=item.order_id,
                invoice_id=item.invoice_id,
                tracking_event_id=item.tracking_event_id,
                policy_id=item.policy_id,
                summary=item.summary,
                evidence_json=item.evidence_json,
                detected_at=ref_time,
            )
            session.add(exc_row)
            session.flush()

            if item.impact is not None:
                existing_imp = session.scalar(
                    select(FinancialImpact).where(
                        FinancialImpact.impact_key == item.impact.impact_key
                    )
                )
                if existing_imp is None:
                    session.add(
                        FinancialImpact(
                            impact_key=item.impact.impact_key,
                            exception_id=exc_row.id,
                            order_id=item.impact.order_id,
                            invoice_id=item.impact.invoice_id,
                            policy_id=item.impact.policy_id,
                            impact_type=item.impact.impact_type,
                            currency="USD",
                            expected_amount=item.impact.expected_amount,
                            actual_amount=item.impact.actual_amount,
                            exposure_amount=item.impact.exposure_amount,
                            settlement_status="UNSETTLED",
                            calculation_notes=item.impact.calculation_notes,
                        )
                    )
            created_count += 1

    session.flush()
    summary = build_financial_summary(session)

    run.orders_evaluated = len(orders)
    run.invoices_evaluated = len(invoices)
    run.tracking_events_evaluated = len(events)
    run.exceptions_created = created_count
    run.exceptions_existing = existing_count
    run.total_exposure_usd = Decimal(summary["total_exposure_usd"])
    run.processing_duration_ms = int((time.perf_counter() - started_perf) * 1000)
    run.summary_json = summary
    run.status = "COMPLETED"
    run.completed_at = datetime.now(timezone.utc)

    session.add(
        AuditLog(
            entity_type="reconciliation_run",
            entity_id=str(run.id),
            action="RECONCILIATION_COMPLETED",
            actor="reconciliation_engine",
            new_state={
                "exceptions_created": created_count,
                "exceptions_existing": existing_count,
                "total_exposure_usd": summary["total_exposure_usd"],
            },
            metadata_json={"reference_time": ref_time.isoformat()},
            occurred_at=run.completed_at,
        )
    )
    session.flush()
    return run
