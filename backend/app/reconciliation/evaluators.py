"""Deterministic evaluators for the four required SWIFTSHIP exception categories."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from app.models.logistics import Invoice, Order, TrackingEvent
from app.models.policy import CarrierPolicy
from app.seed.policies import compute_expected_shipping_cost

STALLED_THRESHOLD = timedelta(hours=48)


@dataclass
class DetectedImpact:
    impact_key: str
    impact_type: str
    expected_amount: Decimal
    actual_amount: Decimal
    exposure_amount: Decimal
    calculation_notes: str
    order_id: uuid.UUID | None = None
    invoice_id: uuid.UUID | None = None
    policy_id: uuid.UUID | None = None


@dataclass
class DetectedException:
    exception_key: str
    exception_category: str
    exception_code: str
    severity: str
    carrier_code: str | None
    customer_tier: str | None
    summary: str
    evidence_json: dict[str, Any]
    order_id: uuid.UUID | None = None
    invoice_id: uuid.UUID | None = None
    tracking_event_id: uuid.UUID | None = None
    policy_id: uuid.UUID | None = None
    impact: DetectedImpact | None = None


def _get_policy(
    policies: dict[tuple[str, str], CarrierPolicy],
    carrier_code: str,
    customer_tier: str,
) -> CarrierPolicy | None:
    return policies.get((carrier_code, customer_tier))


def evaluate_sla_breach(
    order: Order,
    events: list[TrackingEvent],
    policies: dict[tuple[str, str], CarrierPolicy],
    reference_time: datetime,
) -> DetectedException | None:
    """Detect delivered-late or overdue-undelivered shipments against promised_delivery_at."""
    if order.order_status == "CANCELLED":
        return None

    # Determine authoritative delivery timestamp from chronological tracking events or order
    delivered_events = [e for e in events if e.event_type == "DELIVERED"]
    delivered_ts = (
        delivered_events[-1].event_timestamp if delivered_events else order.delivered_at
    )

    is_delivered_late = (
        delivered_ts is not None and delivered_ts > order.promised_delivery_at
    )
    is_overdue_undelivered = (
        delivered_ts is None and reference_time > order.promised_delivery_at
    )

    if not is_delivered_late and not is_overdue_undelivered:
        return None

    policy = _get_policy(policies, order.carrier_code, order.customer_tier)
    penalty = policy.sla_penalty_amount if policy else Decimal("0.0000")
    code = (
        "SLA_BREACH_ENTERPRISE"
        if order.customer_tier == "ENTERPRISE"
        else "SLA_BREACH_STANDARD"
    )
    severity = "HIGH" if order.customer_tier == "ENTERPRISE" else "MEDIUM"

    breach_hours = (
        round(
            ((delivered_ts or reference_time) - order.promised_delivery_at).total_seconds()
            / 3600,
            2,
        )
    )
    status_desc = (
        f"delivered {breach_hours}h after promised window"
        if is_delivered_late
        else f"still undelivered {breach_hours}h past promised window"
    )

    return DetectedException(
        exception_key=f"SLA_BREACH:{order.source_order_id}",
        exception_category="SLA_BREACH",
        exception_code=code,
        severity=severity,
        carrier_code=order.carrier_code,
        customer_tier=order.customer_tier,
        order_id=order.id,
        tracking_event_id=delivered_events[-1].id if delivered_events else None,
        policy_id=policy.id if policy else None,
        summary=f"{order.customer_tier} order {order.source_order_id} ({order.carrier_code}) {status_desc}.",
        evidence_json={
            "source_order_id": order.source_order_id,
            "tracking_number": order.tracking_number,
            "customer_tier": order.customer_tier,
            "promised_delivery_at": order.promised_delivery_at.isoformat(),
            "delivered_at": delivered_ts.isoformat() if delivered_ts else None,
            "reference_time": reference_time.isoformat(),
            "breach_hours": breach_hours,
            "is_illustrative_policy": policy.is_illustrative_demo if policy else True,
            "sla_penalty_usd": str(penalty),
        },
        impact=DetectedImpact(
            impact_key=f"IMPACT:SLA:{order.source_order_id}",
            impact_type="SLA_PENALTY_EXPOSURE",
            expected_amount=Decimal("0.0000"),
            actual_amount=penalty,
            exposure_amount=penalty,
            calculation_notes=(
                f"Illustrative {order.customer_tier} SLA penalty per "
                f"{order.carrier_code}/{order.customer_tier} policy."
            ),
            order_id=order.id,
            policy_id=policy.id if policy else None,
        ),
    )


def evaluate_billing_for_order(
    order: Order,
    order_invoices: list[Invoice],
    policies: dict[tuple[str, str], CarrierPolicy],
) -> list[DetectedException]:
    """Evaluate rate overcharges, cancelled-order billing, and logical duplicate invoices.

    Double-counting protection:
    - Cancelled order invoices are attributed solely to CANCELLED_ORDER_BILLED.
    - For active orders, the primary invoice is checked for RATE_OVERCHARGE;
      any additional distinct invoices for the same order are attributed solely
      to DUPLICATE_INVOICE_LOGICAL.
    """
    results: list[DetectedException] = []
    if not order_invoices:
        return results

    policy = _get_policy(policies, order.carrier_code, order.customer_tier)

    if order.order_status == "CANCELLED":
        for inv in order_invoices:
            results.append(
                DetectedException(
                    exception_key=f"CANCELLED_BILLED:{order.source_order_id}:{inv.source_invoice_id}",
                    exception_category="BILLING_OVERCHARGE",
                    exception_code="CANCELLED_ORDER_BILLED",
                    severity="CRITICAL",
                    carrier_code=inv.carrier_code,
                    customer_tier=order.customer_tier,
                    order_id=order.id,
                    invoice_id=inv.id,
                    policy_id=policy.id if policy else None,
                    summary=(
                        f"Invoice {inv.invoice_number} ({inv.source_invoice_id}) billed "
                        f"${inv.billed_amount} USD for cancelled order {order.source_order_id}."
                    ),
                    evidence_json={
                        "source_order_id": order.source_order_id,
                        "source_invoice_id": inv.source_invoice_id,
                        "invoice_number": inv.invoice_number,
                        "order_status": order.order_status,
                        "original_amount": str(inv.original_billed_amount),
                        "original_currency": inv.original_currency,
                        "fx_rate_used": str(inv.fx_rate_used),
                        "normalized_amount_usd": str(inv.billed_amount),
                    },
                    impact=DetectedImpact(
                        impact_key=f"IMPACT:CANCELLED:{inv.carrier_code}:{inv.source_invoice_id}",
                        impact_type="INVALID_BILLING_EXPOSURE",
                        expected_amount=Decimal("0.0000"),
                        actual_amount=inv.billed_amount,
                        exposure_amount=inv.billed_amount,
                        calculation_notes="Full billed USD amount for cancelled shipment.",
                        order_id=order.id,
                        invoice_id=inv.id,
                        policy_id=policy.id if policy else None,
                    ),
                )
            )
        return results

    # Primary invoice vs logical duplicate invoices
    primary_inv = order_invoices[0]
    if policy is not None:
        contracted = compute_expected_shipping_cost(
            {
                "base_rate": policy.base_rate,
                "rate_per_kg": policy.rate_per_kg,
                "fuel_surcharge_pct": policy.fuel_surcharge_pct,
            },
            order.weight_kg,
        )
        pct_tol = (contracted * policy.invoice_tolerance_pct).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        tolerance = max(policy.invoice_tolerance_abs, pct_tol)
        excess = (primary_inv.billed_amount - contracted).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        if excess > tolerance:
            results.append(
                DetectedException(
                    exception_key=f"OVERCHARGE:{primary_inv.carrier_code}:{primary_inv.source_invoice_id}",
                    exception_category="BILLING_OVERCHARGE",
                    exception_code="RATE_OVERCHARGE",
                    severity="HIGH",
                    carrier_code=primary_inv.carrier_code,
                    customer_tier=order.customer_tier,
                    order_id=order.id,
                    invoice_id=primary_inv.id,
                    policy_id=policy.id,
                    summary=(
                        f"Invoice {primary_inv.invoice_number} billed ${primary_inv.billed_amount} USD "
                        f"vs contracted ${contracted} USD (+${excess} USD overcharge)."
                    ),
                    evidence_json={
                        "source_order_id": order.source_order_id,
                        "source_invoice_id": primary_inv.source_invoice_id,
                        "invoice_number": primary_inv.invoice_number,
                        "original_amount": str(primary_inv.original_billed_amount),
                        "original_currency": primary_inv.original_currency,
                        "fx_rate_used": str(primary_inv.fx_rate_used),
                        "fx_effective_date": primary_inv.fx_effective_date.isoformat()
                        if primary_inv.fx_effective_date
                        else None,
                        "normalized_amount_usd": str(primary_inv.billed_amount),
                        "contracted_amount_usd": str(contracted),
                        "tolerance_usd": str(tolerance),
                        "excess_amount_usd": str(excess),
                        "is_illustrative_policy": policy.is_illustrative_demo,
                    },
                    impact=DetectedImpact(
                        impact_key=f"IMPACT:OVERCHARGE:{primary_inv.carrier_code}:{primary_inv.source_invoice_id}",
                        impact_type="OVERCHARGE_EXPOSURE",
                        expected_amount=contracted,
                        actual_amount=primary_inv.billed_amount,
                        exposure_amount=excess,
                        calculation_notes=(
                            "Normalized billed USD minus illustrative contracted USD rate."
                        ),
                        order_id=order.id,
                        invoice_id=primary_inv.id,
                        policy_id=policy.id,
                    ),
                )
            )

    # Logical duplicate invoices (distinct source_invoice_id billing same order)
    for dup_inv in order_invoices[1:]:
        results.append(
            DetectedException(
                exception_key=f"DUP_INVOICE:{dup_inv.carrier_code}:{dup_inv.source_invoice_id}",
                exception_category="BILLING_OVERCHARGE",
                exception_code="DUPLICATE_INVOICE_LOGICAL",
                severity="HIGH",
                carrier_code=dup_inv.carrier_code,
                customer_tier=order.customer_tier,
                order_id=order.id,
                invoice_id=dup_inv.id,
                policy_id=policy.id if policy else None,
                summary=(
                    f"Logical duplicate invoice {dup_inv.invoice_number} ({dup_inv.source_invoice_id}) "
                    f"billed ${dup_inv.billed_amount} USD for already-billed order {order.source_order_id}."
                ),
                evidence_json={
                    "source_order_id": order.source_order_id,
                    "primary_invoice_id": primary_inv.source_invoice_id,
                    "duplicate_invoice_id": dup_inv.source_invoice_id,
                    "duplicate_invoice_number": dup_inv.invoice_number,
                    "original_amount": str(dup_inv.original_billed_amount),
                    "original_currency": dup_inv.original_currency,
                    "fx_rate_used": str(dup_inv.fx_rate_used),
                    "normalized_amount_usd": str(dup_inv.billed_amount),
                },
                impact=DetectedImpact(
                    impact_key=f"IMPACT:DUP_INVOICE:{dup_inv.carrier_code}:{dup_inv.source_invoice_id}",
                    impact_type="DUPLICATE_BILLING_EXPOSURE",
                    expected_amount=Decimal("0.0000"),
                    actual_amount=dup_inv.billed_amount,
                    exposure_amount=dup_inv.billed_amount,
                    calculation_notes="Full billed USD amount of duplicate invoice for same order.",
                    order_id=order.id,
                    invoice_id=dup_inv.id,
                    policy_id=policy.id if policy else None,
                ),
            )
        )

    return results


def evaluate_stalled_shipment(
    order: Order,
    events: list[TrackingEvent],
    reference_time: datetime,
) -> DetectedException | None:
    """Detect in-transit shipments with no tracking update for > 48 hours."""
    if order.order_status in ("DELIVERED", "CANCELLED"):
        return None
    if not events:
        return None

    latest_event = events[-1]
    if latest_event.event_type == "DELIVERED":
        return None

    elapsed = reference_time - latest_event.event_timestamp
    if elapsed <= STALLED_THRESHOLD:
        return None

    elapsed_hours = round(elapsed.total_seconds() / 3600, 2)
    return DetectedException(
        exception_key=f"STALLED_SHIPMENT:{order.source_order_id}",
        exception_category="STALLED_SHIPMENT",
        exception_code="STALLED_SHIPMENT",
        severity="MEDIUM",
        carrier_code=order.carrier_code,
        customer_tier=order.customer_tier,
        order_id=order.id,
        tracking_event_id=latest_event.id,
        summary=(
            f"Order {order.source_order_id} ({order.carrier_code}) stalled at "
            f"{latest_event.event_type} for {elapsed_hours}h (>48h threshold)."
        ),
        evidence_json={
            "source_order_id": order.source_order_id,
            "tracking_number": order.tracking_number,
            "last_event_id": latest_event.source_event_id,
            "last_event_type": latest_event.event_type,
            "last_event_timestamp": latest_event.event_timestamp.isoformat(),
            "reference_time": reference_time.isoformat(),
            "elapsed_hours": elapsed_hours,
        },
        impact=None,
    )


def evaluate_orphans_and_conflicts(
    orders: list[Order],
    events_by_order: dict[uuid.UUID, list[TrackingEvent]],
    orphan_events: list[TrackingEvent],
    orphan_invoices: list[Invoice],
) -> list[DetectedException]:
    """Detect orphan tracking/billing records and contradictory shipment statuses."""
    results: list[DetectedException] = []

    for evt in orphan_events:
        results.append(
            DetectedException(
                exception_key=f"ORPHAN_TRACKING:{evt.carrier_code}:{evt.source_event_id}",
                exception_category="ORPHAN_OR_CONFLICT",
                exception_code="ORPHAN_TRACKING_EVENT",
                severity="LOW",
                carrier_code=evt.carrier_code,
                customer_tier=None,
                tracking_event_id=evt.id,
                summary=(
                    f"Tracking event {evt.source_event_id} ({evt.carrier_code}, "
                    f"tracking {evt.tracking_number}) has no matching ERP order."
                ),
                evidence_json={
                    "source_event_id": evt.source_event_id,
                    "carrier_code": evt.carrier_code,
                    "tracking_number": evt.tracking_number,
                    "event_type": evt.event_type,
                    "event_timestamp": evt.event_timestamp.isoformat(),
                },
                impact=None,
            )
        )

    for inv in orphan_invoices:
        results.append(
            DetectedException(
                exception_key=f"ORPHAN_INVOICE:{inv.carrier_code}:{inv.source_invoice_id}",
                exception_category="ORPHAN_OR_CONFLICT",
                exception_code="ORPHAN_INVOICE",
                severity="HIGH",
                carrier_code=inv.carrier_code,
                customer_tier=None,
                invoice_id=inv.id,
                summary=(
                    f"Invoice {inv.invoice_number} ({inv.source_invoice_id}, {inv.carrier_code}) "
                    f"billed ${inv.billed_amount} USD with no matching ERP order."
                ),
                evidence_json={
                    "source_invoice_id": inv.source_invoice_id,
                    "invoice_number": inv.invoice_number,
                    "carrier_code": inv.carrier_code,
                    "tracking_number": inv.tracking_number,
                    "source_order_id": inv.source_order_id,
                    "original_amount": str(inv.original_billed_amount),
                    "original_currency": inv.original_currency,
                    "fx_rate_used": str(inv.fx_rate_used),
                    "normalized_amount_usd": str(inv.billed_amount),
                },
                impact=DetectedImpact(
                    impact_key=f"IMPACT:ORPHAN_INV:{inv.carrier_code}:{inv.source_invoice_id}",
                    impact_type="INVALID_BILLING_EXPOSURE",
                    expected_amount=Decimal("0.0000"),
                    actual_amount=inv.billed_amount,
                    exposure_amount=inv.billed_amount,
                    calculation_notes="Full billed USD amount for orphan invoice with no ERP order.",
                    invoice_id=inv.id,
                ),
            )
        )

    for order in orders:
        evts = events_by_order.get(order.id, [])
        if order.order_status == "CANCELLED" and evts:
            latest = evts[-1]
            results.append(
                DetectedException(
                    exception_key=f"CONTRADICTORY_STATUS:CANCELLED_TRACKED:{order.source_order_id}",
                    exception_category="ORPHAN_OR_CONFLICT",
                    exception_code="CONTRADICTORY_STATUS",
                    severity="HIGH",
                    carrier_code=order.carrier_code,
                    customer_tier=order.customer_tier,
                    order_id=order.id,
                    tracking_event_id=latest.id,
                    summary=(
                        f"Order {order.source_order_id} is CANCELLED in ERP but has "
                        f"carrier tracking activity ({latest.event_type})."
                    ),
                    evidence_json={
                        "source_order_id": order.source_order_id,
                        "order_status": order.order_status,
                        "tracking_event_id": latest.source_event_id,
                        "tracking_event_type": latest.event_type,
                        "event_timestamp": latest.event_timestamp.isoformat(),
                    },
                    impact=None,
                )
            )
        elif order.order_status == "CREATED" and any(
            e.event_type == "DELIVERED" for e in evts
        ):
            deliv = [e for e in evts if e.event_type == "DELIVERED"][-1]
            results.append(
                DetectedException(
                    exception_key=f"CONTRADICTORY_STATUS:CREATED_DELIVERED:{order.source_order_id}",
                    exception_category="ORPHAN_OR_CONFLICT",
                    exception_code="CONTRADICTORY_STATUS",
                    severity="MEDIUM",
                    carrier_code=order.carrier_code,
                    customer_tier=order.customer_tier,
                    order_id=order.id,
                    tracking_event_id=deliv.id,
                    summary=(
                        f"Order {order.source_order_id} is still CREATED in ERP but "
                        f"has a DELIVERED tracking event."
                    ),
                    evidence_json={
                        "source_order_id": order.source_order_id,
                        "order_status": order.order_status,
                        "tracking_event_id": deliv.source_event_id,
                        "event_timestamp": deliv.event_timestamp.isoformat(),
                    },
                    impact=None,
                )
            )

    return results
