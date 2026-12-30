"""Financial exposure aggregation and deterministic top-3 corrective action ranking."""

from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.ingestion import QuarantineRecord
from app.models.logistics import Invoice, Order, TrackingEvent
from app.models.reconciliation import FinancialImpact, ReconciliationException


def build_financial_summary(session: Session) -> dict[str, Any]:
    """Compute exact Decimal financial exposure breakdowns from persisted impacts & exceptions."""
    exceptions = session.scalars(select(ReconciliationException)).all()
    impacts = session.scalars(select(FinancialImpact)).all()
    total_orders = session.scalar(select(func.count(Order.id))) or 0
    quarantined_open = (
        session.scalar(
            select(func.count(QuarantineRecord.id)).where(
                QuarantineRecord.resolution_status == "OPEN"
            )
        )
        or 0
    )

    exc_by_id = {e.id: e for e in exceptions}

    total_exposure = Decimal("0.0000")
    by_category_amt: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    by_category_cnt: dict[str, int] = defaultdict(int)
    by_carrier_amt: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    by_carrier_cnt: dict[str, int] = defaultdict(int)
    by_tier_amt: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    by_tier_cnt: dict[str, int] = defaultdict(int)
    by_impact_type: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))

    for exc in exceptions:
        by_category_cnt[exc.exception_category] += 1
        carrier_key = exc.carrier_code or "UNKNOWN"
        by_carrier_cnt[carrier_key] += 1
        tier_key = exc.customer_tier or "UNASSIGNED"
        by_tier_cnt[tier_key] += 1

    for imp in impacts:
        amt = imp.exposure_amount
        total_exposure += amt
        by_impact_type[imp.impact_type] += amt
        exc = exc_by_id.get(imp.exception_id)
        if exc is not None:
            by_category_amt[exc.exception_category] += amt
            carrier_key = exc.carrier_code or "UNKNOWN"
            by_carrier_amt[carrier_key] += amt
            tier_key = exc.customer_tier or "UNASSIGNED"
            by_tier_amt[tier_key] += amt

    by_category = [
        {
            "category": cat,
            "exception_count": by_category_cnt[cat],
            "exposure_usd": str(by_category_amt[cat].quantize(Decimal("0.0001"))),
        }
        for cat in sorted(by_category_cnt.keys())
    ]

    by_carrier = [
        {
            "carrier_code": carrier,
            "exception_count": by_carrier_cnt[carrier],
            "exposure_usd": str(by_carrier_amt[carrier].quantize(Decimal("0.0001"))),
        }
        for carrier in sorted(by_carrier_cnt.keys())
    ]

    by_tier = [
        {
            "customer_tier": tier,
            "exception_count": by_tier_cnt[tier],
            "exposure_usd": str(by_tier_amt[tier].quantize(Decimal("0.0001"))),
        }
        for tier in sorted(by_tier_cnt.keys())
    ]

    top_three = rank_top_three_fixes(exceptions, impacts, exc_by_id)
    sla_breach_count = by_category_cnt.get("SLA_BREACH", 0)
    sla_breach_rate_pct = (
        str(
            (Decimal(sla_breach_count) * Decimal("100") / Decimal(total_orders)).quantize(
                Decimal("0.01")
            )
        )
        if total_orders > 0
        else "0.00"
    )
    overcharges_count = by_category_cnt.get("BILLING_OVERCHARGE", 0)

    # Compute exact dataset observation window across all 3 source systems:
    # ERP orders (shipped_at, delivered_at, promised_delivery_at, source_updated_at),
    # Carrier tracking (event_timestamp), and Carrier billing (invoice_date).
    # Excludes future due_date so payment terms do not inflate the operational window.
    ts_queries = [
        select(func.min(Order.shipped_at), func.max(Order.shipped_at)),
        select(func.min(Order.delivered_at), func.max(Order.delivered_at)),
        select(func.min(Order.promised_delivery_at), func.max(Order.promised_delivery_at)),
        select(func.min(Order.source_updated_at), func.max(Order.source_updated_at)),
        select(func.min(TrackingEvent.event_timestamp), func.max(TrackingEvent.event_timestamp)),
        select(func.min(Invoice.invoice_date), func.max(Invoice.invoice_date)),
    ]
    all_points: list = []
    for q in ts_queries:
        lo, hi = session.execute(q).first() or (None, None)
        if lo is not None:
            all_points.append(lo)
        if hi is not None:
            all_points.append(hi)

    window_start = min(all_points) if all_points else None
    window_end = max(all_points) if all_points else None
    window_days = (
        round((window_end - window_start).total_seconds() / 86400, 2)
        if window_start and window_end
        else 0.0
    )

    historical_disputed_billing = (
        by_impact_type.get("OVERCHARGE_EXPOSURE", Decimal("0.0000"))
        + by_impact_type.get("INVALID_BILLING_EXPOSURE", Decimal("0.0000"))
        + by_impact_type.get("DUPLICATE_BILLING_EXPOSURE", Decimal("0.0000"))
    ).quantize(Decimal("0.0001"))
    sla_penalty_exposure = by_impact_type.get(
        "SLA_PENALTY_EXPOSURE", Decimal("0.0000")
    ).quantize(Decimal("0.0001"))
    non_financial_ops_count = sum(
        1 for e in exceptions if e.exception_category == "STALLED_SHIPMENT"
    ) + sum(
        1
        for e in exceptions
        if e.exception_code in ("ORPHAN_TRACKING_EVENT", "CONTRADICTORY_STATUS")
    )

    return {
        "currency": "USD",
        "total_orders": total_orders,
        "total_exceptions": len(exceptions),
        "sla_breach_count": sla_breach_count,
        "sla_breach_rate_pct": sla_breach_rate_pct,
        "overcharges_count": overcharges_count,
        "quarantined_open": quarantined_open,
        "total_exposure_usd": str(total_exposure.quantize(Decimal("0.0001"))),
        "observation_window": {
            "start_at": window_start.isoformat() if window_start else None,
            "end_at": window_end.isoformat() if window_end else None,
            "window_days": window_days,
            "is_full_month": window_days >= 28.0,
            "sources_included": ["ERP_ORDERS", "CARRIER_TRACKING", "CARRIER_BILLING"],
        },
        "financial_distinction": {
            "historical_disputed_billing_usd": str(historical_disputed_billing),
            "potential_ap_recovery_usd": str(historical_disputed_billing),
            "sla_penalty_exposure_usd": str(sla_penalty_exposure),
            "non_financial_operational_risk_count": non_financial_ops_count,
            "monthly_projection_supported": window_days >= 28.0,
            "note": (
                "Historical Disputed Billing / Potential AP Recovery represents one-time "
                "disputable charges (never multiplied by 30/window_days). SLA Penalty Exposure "
                "represents illustrative penalty risk. Identification does not mean funds are recovered."
            ),
        },
        "by_category": by_category,
        "by_carrier": by_carrier,
        "by_customer_tier": by_tier,
        "by_impact_type": {
            k: str(v.quantize(Decimal("0.0001"))) for k, v in sorted(by_impact_type.items())
        },
        "top_three_actions": top_three,
    }


def rank_top_three_fixes(
    exceptions: list[ReconciliationException],
    impacts: list[FinancialImpact],
    exc_by_id: dict,
) -> list[dict[str, Any]]:
    """Rank the 3 highest-value corrective actions from actual calculated exposure."""
    action_defs = {
        "SLA_BREACH_ENTERPRISE": (
            "Enterprise SLA improvement & carrier escalation",
            "FUTURE_SAVINGS",
        ),
        "SLA_BREACH_STANDARD": (
            "Standard-tier SLA routing & transit optimization",
            "FUTURE_SAVINGS",
        ),
        "RATE_OVERCHARGE": (
            "Carrier billing rate & accessorial dispute recovery",
            "POTENTIAL_RECOVERY",
        ),
        "CANCELLED_ORDER_BILLED": (
            "Cancelled-shipment billing prevention & credit memo recovery",
            "POTENTIAL_RECOVERY",
        ),
        "DUPLICATE_INVOICE_LOGICAL": (
            "Duplicate invoice prevention & AP credit recovery",
            "POTENTIAL_RECOVERY",
        ),
        "ORPHAN_INVOICE": (
            "Orphan invoice investigation & unmatched charge recovery",
            "POTENTIAL_RECOVERY",
        ),
    }

    totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    counts: dict[str, int] = defaultdict(int)
    carriers: dict[str, set[str]] = defaultdict(set)

    for imp in impacts:
        exc = exc_by_id.get(imp.exception_id)
        if exc is None or exc.exception_code not in action_defs:
            continue
        code = exc.exception_code
        totals[code] += imp.exposure_amount
        counts[code] += 1
        if exc.carrier_code:
            carriers[code].add(exc.carrier_code)

    ranked_codes = sorted(
        totals.keys(),
        key=lambda c: (-totals[c], -counts[c], c),
    )[:3]

    recommendations: list[dict[str, Any]] = []
    for rank_idx, code in enumerate(ranked_codes, start=1):
        title, value_type = action_defs[code]
        amt = totals[code].quantize(Decimal("0.0001"))
        recommendations.append(
            {
                "rank": rank_idx,
                "action_category": code,
                "recommended_fix": title,
                "value_type": value_type,
                "carriers": sorted(carriers[code]),
                "affected_records": counts[code],
                "amount_usd": str(amt),
                "calculation_explanation": (
                    f"Sum of {counts[code]} persisted {code} financial impact(s) "
                    f"totaling ${amt} USD ({value_type.lower().replace('_', ' ')})."
                ),
            }
        )
    return recommendations
