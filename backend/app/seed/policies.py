"""Illustrative demo carrier rate, tolerance, and SLA policy definitions.

NOTE: These values are illustrative demo policies created for Phase 1 testing
and do not represent actual SwiftShip carrier contracts.
"""

from datetime import datetime, timezone
from decimal import Decimal

EFFECTIVE_FROM = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

ILLUSTRATIVE_DEMO_POLICIES: list[dict] = [
    {
        "carrier_code": "FEDEX",
        "customer_tier": "ENTERPRISE",
        "service_level": "EXPRESS",
        "currency": "USD",
        "base_rate": Decimal("25.0000"),
        "rate_per_kg": Decimal("1.5000"),
        "fuel_surcharge_pct": Decimal("0.1200"),
        "invoice_tolerance_abs": Decimal("2.0000"),
        "invoice_tolerance_pct": Decimal("0.0200"),
        "sla_delivery_hours": 24,
        "sla_penalty_amount": Decimal("50.0000"),
        "is_illustrative_demo": True,
        "effective_from": EFFECTIVE_FROM,
        "notes": "Illustrative demo policy for FedEx Enterprise Express (non-contractual).",
    },
    {
        "carrier_code": "FEDEX",
        "customer_tier": "STANDARD",
        "service_level": "GROUND",
        "currency": "USD",
        "base_rate": Decimal("12.0000"),
        "rate_per_kg": Decimal("0.8500"),
        "fuel_surcharge_pct": Decimal("0.1000"),
        "invoice_tolerance_abs": Decimal("2.0000"),
        "invoice_tolerance_pct": Decimal("0.0200"),
        "sla_delivery_hours": 72,
        "sla_penalty_amount": Decimal("15.0000"),
        "is_illustrative_demo": True,
        "effective_from": EFFECTIVE_FROM,
        "notes": "Illustrative demo policy for FedEx Standard Ground (non-contractual).",
    },
    {
        "carrier_code": "UPS",
        "customer_tier": "ENTERPRISE",
        "service_level": "EXPRESS",
        "currency": "USD",
        "base_rate": Decimal("24.0000"),
        "rate_per_kg": Decimal("1.4500"),
        "fuel_surcharge_pct": Decimal("0.1200"),
        "invoice_tolerance_abs": Decimal("2.0000"),
        "invoice_tolerance_pct": Decimal("0.0200"),
        "sla_delivery_hours": 24,
        "sla_penalty_amount": Decimal("50.0000"),
        "is_illustrative_demo": True,
        "effective_from": EFFECTIVE_FROM,
        "notes": "Illustrative demo policy for UPS Enterprise Express (non-contractual).",
    },
    {
        "carrier_code": "UPS",
        "customer_tier": "STANDARD",
        "service_level": "GROUND",
        "currency": "USD",
        "base_rate": Decimal("11.5000"),
        "rate_per_kg": Decimal("0.8000"),
        "fuel_surcharge_pct": Decimal("0.1000"),
        "invoice_tolerance_abs": Decimal("2.0000"),
        "invoice_tolerance_pct": Decimal("0.0200"),
        "sla_delivery_hours": 72,
        "sla_penalty_amount": Decimal("15.0000"),
        "is_illustrative_demo": True,
        "effective_from": EFFECTIVE_FROM,
        "notes": "Illustrative demo policy for UPS Standard Ground (non-contractual).",
    },
    {
        "carrier_code": "DHL",
        "customer_tier": "ENTERPRISE",
        "service_level": "PRIORITY",
        "currency": "USD",
        "base_rate": Decimal("30.0000"),
        "rate_per_kg": Decimal("1.8000"),
        "fuel_surcharge_pct": Decimal("0.1400"),
        "invoice_tolerance_abs": Decimal("2.5000"),
        "invoice_tolerance_pct": Decimal("0.0200"),
        "sla_delivery_hours": 36,
        "sla_penalty_amount": Decimal("60.0000"),
        "is_illustrative_demo": True,
        "effective_from": EFFECTIVE_FROM,
        "notes": "Illustrative demo policy for DHL Enterprise Priority (non-contractual).",
    },
    {
        "carrier_code": "DHL",
        "customer_tier": "STANDARD",
        "service_level": "GROUND",
        "currency": "USD",
        "base_rate": Decimal("14.0000"),
        "rate_per_kg": Decimal("0.9500"),
        "fuel_surcharge_pct": Decimal("0.1100"),
        "invoice_tolerance_abs": Decimal("2.5000"),
        "invoice_tolerance_pct": Decimal("0.0200"),
        "sla_delivery_hours": 96,
        "sla_penalty_amount": Decimal("20.0000"),
        "is_illustrative_demo": True,
        "effective_from": EFFECTIVE_FROM,
        "notes": "Illustrative demo policy for DHL Standard Ground (non-contractual).",
    },
]


def get_policy(carrier_code: str, customer_tier: str) -> dict:
    """Return the illustrative policy dict for a carrier and customer tier."""
    for policy in ILLUSTRATIVE_DEMO_POLICIES:
        if (
            policy["carrier_code"] == carrier_code
            and policy["customer_tier"] == customer_tier
        ):
            return policy
    raise KeyError(f"No policy for {carrier_code}/{customer_tier}")


def compute_expected_shipping_cost(policy: dict, weight_kg: Decimal) -> Decimal:
    """Compute exact Decimal expected shipping cost rounded to 4 decimal places."""
    subtotal = policy["base_rate"] + (policy["rate_per_kg"] * weight_kg)
    total = subtotal * (Decimal("1") + policy["fuel_surcharge_pct"])
    return total.quantize(Decimal("0.0001"))
