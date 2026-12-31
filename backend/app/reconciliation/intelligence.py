"""SQL-side financial exposure aggregation and deterministic top-3 corrective action ranking."""

from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.ingestion import QuarantineRecord
from app.models.logistics import Invoice, Order, TrackingEvent
from app.models.reconciliation import FinancialImpact, ReconciliationException

ACTION_DEFS: dict[str, tuple[str, str]] = {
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


def build_financial_summary(session: Session) -> dict[str, Any]:
    """Compute exact Decimal financial exposure breakdowns via PostgreSQL SQL aggregations."""
    non_fin_expr = case(
        (
            (ReconciliationException.exception_category == "STALLED_SHIPMENT")
            | (
                ReconciliationException.exception_code.in_(
                    ("ORPHAN_TRACKING_EVENT", "CONTRADICTORY_STATUS")
                )
            ),
            1,
        ),
        else_=0,
    )

    exc_rows = session.execute(
        select(
            ReconciliationException.exception_category,
            ReconciliationException.carrier_code,
            ReconciliationException.customer_tier,
            func.count(ReconciliationException.id),
            func.coalesce(func.sum(non_fin_expr), 0),
        ).group_by(
            ReconciliationException.exception_category,
            ReconciliationException.carrier_code,
            ReconciliationException.customer_tier,
        )
    ).all()

    total_exceptions = 0
    non_financial_ops_count = 0
    by_category_cnt: dict[str, int] = defaultdict(int)
    by_carrier_cnt: dict[str, int] = defaultdict(int)
    by_tier_cnt: dict[str, int] = defaultdict(int)

    for cat, carrier_raw, tier_raw, cnt, non_fin in exc_rows:
        carrier = carrier_raw or "UNKNOWN"
        tier = tier_raw or "UNASSIGNED"
        c_int = int(cnt)
        total_exceptions += c_int
        non_financial_ops_count += int(non_fin)
        by_category_cnt[cat] += c_int
        by_carrier_cnt[carrier] += c_int
        by_tier_cnt[tier] += c_int

    imp_rows = session.execute(
        select(
            ReconciliationException.exception_category,
            ReconciliationException.carrier_code,
            ReconciliationException.customer_tier,
            FinancialImpact.impact_type,
            func.coalesce(func.sum(FinancialImpact.exposure_amount), Decimal("0.0000")),
        )
        .select_from(FinancialImpact)
        .outerjoin(
            ReconciliationException,
            ReconciliationException.id == FinancialImpact.exception_id,
        )
        .group_by(
            ReconciliationException.exception_category,
            ReconciliationException.carrier_code,
            ReconciliationException.customer_tier,
            FinancialImpact.impact_type,
        )
    ).all()

    total_exposure = Decimal("0.0000")
    by_category_amt: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    by_carrier_amt: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    by_tier_amt: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    by_impact_type: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))

    for cat, carrier_raw, tier_raw, imp_type, amt_raw in imp_rows:
        carrier = carrier_raw or "UNKNOWN"
        tier = tier_raw or "UNASSIGNED"
        amt = Decimal(amt_raw)
        total_exposure += amt
        by_impact_type[imp_type] += amt
        if cat is not None:
            by_category_amt[cat] += amt
            by_carrier_amt[carrier] += amt
            by_tier_amt[tier] += amt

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

    top_three = rank_top_three_fixes_sql(session)

    # Combined Order count + Order 4-column observation window in 1 query
    ord_agg = session.execute(
        select(
            func.count(Order.id),
            func.min(Order.shipped_at),
            func.max(Order.shipped_at),
            func.min(Order.delivered_at),
            func.max(Order.delivered_at),
            func.min(Order.promised_delivery_at),
            func.max(Order.promised_delivery_at),
            func.min(Order.source_updated_at),
            func.max(Order.source_updated_at),
        )
    ).one()
    total_orders = int(ord_agg[0] or 0)

    trk_lo, trk_hi = session.execute(
        select(
            func.min(TrackingEvent.event_timestamp),
            func.max(TrackingEvent.event_timestamp),
        )
    ).one()
    inv_lo, inv_hi = session.execute(
        select(func.min(Invoice.invoice_date), func.max(Invoice.invoice_date))
    ).one()
    quarantined_open = (
        session.scalar(
            select(func.count(QuarantineRecord.id)).where(
                QuarantineRecord.resolution_status == "OPEN"
            )
        )
        or 0
    )

    all_points = [
        ts
        for ts in (*ord_agg[1:], trk_lo, trk_hi, inv_lo, inv_hi)
        if ts is not None
    ]
    window_start = min(all_points) if all_points else None
    window_end = max(all_points) if all_points else None
    window_days = (
        round((window_end - window_start).total_seconds() / 86400, 2)
        if window_start and window_end
        else 0.0
    )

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

    historical_disputed_billing = (
        by_impact_type.get("OVERCHARGE_EXPOSURE", Decimal("0.0000"))
        + by_impact_type.get("INVALID_BILLING_EXPOSURE", Decimal("0.0000"))
        + by_impact_type.get("DUPLICATE_BILLING_EXPOSURE", Decimal("0.0000"))
    ).quantize(Decimal("0.0001"))
    sla_penalty_exposure = by_impact_type.get(
        "SLA_PENALTY_EXPOSURE", Decimal("0.0000")
    ).quantize(Decimal("0.0001"))

    return {
        "currency": "USD",
        "total_orders": total_orders,
        "total_exceptions": total_exceptions,
        "sla_breach_count": sla_breach_count,
        "sla_breach_rate_pct": sla_breach_rate_pct,
        "overcharges_count": overcharges_count,
        "quarantined_open": int(quarantined_open),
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


def rank_top_three_fixes_sql(session: Session) -> list[dict[str, Any]]:
    """Rank the 3 highest-value corrective actions via SQL aggregation."""
    rows = session.execute(
        select(
            ReconciliationException.exception_code,
            func.coalesce(func.sum(FinancialImpact.exposure_amount), Decimal("0.0000")),
            func.count(FinancialImpact.id),
            func.array_agg(
                func.distinct(ReconciliationException.carrier_code)
            ),
        )
        .select_from(FinancialImpact)
        .join(
            ReconciliationException,
            ReconciliationException.id == FinancialImpact.exception_id,
        )
        .where(ReconciliationException.exception_code.in_(tuple(ACTION_DEFS.keys())))
        .group_by(ReconciliationException.exception_code)
    ).all()

    totals: dict[str, Decimal] = {}
    counts: dict[str, int] = {}
    carriers: dict[str, list[str]] = {}
    for code, amt, cnt, carrier_arr in rows:
        totals[code] = Decimal(amt)
        counts[code] = int(cnt)
        carriers[code] = sorted(c for c in (carrier_arr or []) if c is not None)

    ranked_codes = sorted(
        totals.keys(),
        key=lambda c: (-totals[c], -counts[c], c),
    )[:3]

    recommendations: list[dict[str, Any]] = []
    for rank_idx, code in enumerate(ranked_codes, start=1):
        title, value_type = ACTION_DEFS[code]
        amt = totals[code].quantize(Decimal("0.0001"))
        recommendations.append(
            {
                "rank": rank_idx,
                "action_category": code,
                "recommended_fix": title,
                "value_type": value_type,
                "carriers": carriers[code],
                "affected_records": counts[code],
                "amount_usd": str(amt),
                "calculation_explanation": (
                    f"Sum of {counts[code]} persisted {code} financial impact(s) "
                    f"totaling ${amt} USD ({value_type.lower().replace('_', ' ')})."
                ),
            }
        )
    return recommendations
