"""Deterministic synthetic source dataset generator for SWIFTSHIP Phase 1.

Generates raw source JSON files (ERP orders, carrier tracking events, carrier billing)
plus a manifest describing expected valid, duplicate, quarantined, and exception counts
and deterministic Decimal financial exposures.

NOTE: This is synthetic test data, not real SwiftShip operational data.
"""

import json
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.seed.policies import (
    ILLUSTRATIVE_DEMO_POLICIES,
    compute_expected_shipping_cost,
    get_policy,
)

DEFAULT_SEED = 20261230
BASE_TIME = datetime(2026, 12, 1, 8, 0, 0, tzinfo=timezone.utc)
CARRIERS = ["FEDEX", "UPS", "DHL"]
HUBS = ["JFK", "ORD", "DFW", "LAX", "ATL", "SEA"]


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def generate_synthetic_dataset(
    output_dir: Path,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Generate deterministic synthetic source files and manifest.json."""
    rng = random.Random(seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    erp_orders: list[dict[str, Any]] = []
    tracking_events: list[dict[str, Any]] = []
    billing_records: list[dict[str, Any]] = []

    expected_overcharge_exposure = Decimal("0.0000")
    expected_sla_exposure = Decimal("0.0000")
    expected_cancelled_billing_exposure = Decimal("0.0000")
    expected_duplicate_invoice_exposure = Decimal("0.0000")

    event_seq = 1
    invoice_seq = 1

    # 100 valid base ERP orders with deliberate scenario cohorts
    for idx in range(1, 101):
        source_order_id = f"ORD-{10000 + idx}"
        tracking_number = f"TRK-{200000 + idx}"
        carrier = CARRIERS[(idx - 1) % len(CARRIERS)]

        # Assign customer tier deterministically based on scenario cohort
        if 66 <= idx <= 73:
            tier = "ENTERPRISE"
        elif 74 <= idx <= 81:
            tier = "STANDARD"
        else:
            tier = "ENTERPRISE" if idx % 3 == 0 else "STANDARD"

        policy = get_policy(carrier, tier)
        weight_kg = Decimal(str(round(rng.uniform(1.5, 28.0), 3)))
        expected_cost = compute_expected_shipping_cost(policy, weight_kg)

        origin = HUBS[(idx - 1) % len(HUBS)]
        dest = HUBS[(idx + 2) % len(HUBS)]

        shipped_at = BASE_TIME + timedelta(hours=(idx % 48) * 3)
        promised_at = shipped_at + timedelta(hours=policy["sla_delivery_hours"])

        # Cohort behavior
        if idx <= 61:
            # 1. Normal successful shipments
            order_status = "DELIVERED"
            delivered_at = promised_at - timedelta(hours=rng.randint(2, 10))
            scenario = "NORMAL_DELIVERED"
        elif 62 <= idx <= 65:
            # 8. Invoice overcharges (first 4)
            order_status = "DELIVERED"
            delivered_at = promised_at - timedelta(hours=4)
            scenario = "INVOICE_OVERCHARGE"
        elif 66 <= idx <= 73:
            # 2. Enterprise SLA breaches
            order_status = "DELIVERED"
            delivered_at = promised_at + timedelta(hours=rng.randint(6, 20))
            scenario = "SLA_BREACH_ENTERPRISE"
            expected_sla_exposure += policy["sla_penalty_amount"]
        elif 74 <= idx <= 81:
            # 3. Standard-tier SLA breaches
            order_status = "DELIVERED"
            delivered_at = promised_at + timedelta(hours=rng.randint(8, 28))
            scenario = "SLA_BREACH_STANDARD"
            expected_sla_exposure += policy["sla_penalty_amount"]
        elif 82 <= idx <= 86:
            # 7. Stalled shipments (no delivery event)
            order_status = "DISPATCHED"
            delivered_at = None
            scenario = "STALLED_SHIPMENT"
        elif 87 <= idx <= 91:
            # 10. Cancelled orders (87-89 will be improperly billed)
            order_status = "CANCELLED"
            delivered_at = None
            shipped_at_val = None
            scenario = "CANCELLED_ORDER"
        elif 92 <= idx <= 95:
            # 8. Invoice overcharges (second 4)
            order_status = "DELIVERED"
            delivered_at = promised_at - timedelta(hours=3)
            scenario = "INVOICE_OVERCHARGE"
        elif 96 <= idx <= 97:
            # 9. Duplicate invoices (distinct source_invoice_id billing same order)
            order_status = "DELIVERED"
            delivered_at = promised_at - timedelta(hours=5)
            scenario = "DUPLICATE_INVOICE_LOGICAL"
        elif idx == 98:
            # 4. Late-arriving tracking event
            order_status = "DELIVERED"
            delivered_at = promised_at - timedelta(hours=2)
            scenario = "LATE_TRACKING_ARRIVAL"
        elif idx == 99:
            # 6. Out-of-order tracking events
            order_status = "DELIVERED"
            delivered_at = promised_at - timedelta(hours=2)
            scenario = "OUT_OF_ORDER_TRACKING"
        else:
            # 16. Conflicting ERP source record on idx == 100
            order_status = "DELIVERED"
            delivered_at = promised_at - timedelta(hours=2)
            scenario = "CONFLICTING_ORDER_TARGET"

        actual_shipped_at = None if order_status == "CANCELLED" else shipped_at
        # Exercise mixed valid date formats (MM/DD/YYYY, YYYY-MM-DD HH:MM:SS, RFC 2822)
        if idx == 10:
            promised_str = promised_at.strftime("%m/%d/%Y %H:%M:%S")
        elif idx == 11:
            promised_str = promised_at.strftime("%Y-%m-%d %H:%M:%S")
        elif idx == 12:
            promised_str = promised_at.strftime("%a, %d %b %Y %H:%M:%S GMT")
        else:
            promised_str = _iso(promised_at)

        erp_orders.append(
            {
                "source_order_id": source_order_id,
                "tracking_number": tracking_number,
                "carrier_code": carrier,
                "customer_id": f"CUST-{1000 + (idx % 20)}",
                "customer_tier": tier,
                "service_level": policy["service_level"],
                "order_status": order_status,
                "origin_code": origin,
                "destination_code": dest,
                "weight_kg": str(weight_kg),
                "expected_shipping_cost": str(expected_cost),
                "currency": "usd" if idx == 13 else "USD",
                "promised_delivery_at": promised_str,
                "shipped_at": _iso(actual_shipped_at) if actual_shipped_at else None,
                "delivered_at": _iso(delivered_at) if delivered_at else None,
                "source_updated_at": _iso(delivered_at or shipped_at),
                "_synthetic_scenario": scenario,
            }
        )

        # Tracking events for non-cancelled orders
        if order_status != "CANCELLED":
            # PICKED_UP
            pickup_ts = shipped_at
            tracking_events.append(
                {
                    "source_event_id": f"EVT-{event_seq:05d}",
                    "carrier_code": carrier,
                    "tracking_number": tracking_number,
                    "event_type": "PICKED_UP",
                    "event_timestamp": _iso(pickup_ts),
                    "received_at": _iso(pickup_ts + timedelta(minutes=5)),
                    "location_code": origin,
                    "is_late_arrival": False,
                    "is_out_of_order": False,
                }
            )
            event_seq += 1

            # IN_TRANSIT
            transit_ts = shipped_at + timedelta(hours=6)
            tracking_events.append(
                {
                    "source_event_id": f"EVT-{event_seq:05d}",
                    "carrier_code": carrier,
                    "tracking_number": tracking_number,
                    "event_type": "IN_TRANSIT",
                    "event_timestamp": _iso(transit_ts),
                    "received_at": _iso(transit_ts + timedelta(minutes=8)),
                    "location_code": HUBS[(idx + 1) % len(HUBS)],
                    "is_late_arrival": False,
                    "is_out_of_order": False,
                }
            )
            event_seq += 1

            # DELIVERED (if delivered)
            if delivered_at is not None:
                is_late = scenario == "LATE_TRACKING_ARRIVAL"
                is_ooo = scenario == "OUT_OF_ORDER_TRACKING"
                recv_ts = (
                    delivered_at + timedelta(hours=72)
                    if is_late
                    else delivered_at + timedelta(minutes=10)
                )
                evt_ts = (
                    transit_ts - timedelta(hours=2)
                    if is_ooo
                    else delivered_at
                )
                delivered_evt = {
                    "source_event_id": f"EVT-{event_seq:05d}",
                    "carrier_code": carrier,
                    "tracking_number": tracking_number,
                    "event_type": "DELIVERED",
                    "event_timestamp": _iso(evt_ts),
                    "received_at": _iso(recv_ts),
                    "location_code": dest,
                    "is_late_arrival": is_late,
                    "is_out_of_order": is_ooo,
                }
                tracking_events.append(delivered_evt)
                event_seq += 1

                # 5. Duplicate tracking webhooks (first 4 orders)
                if idx <= 4:
                    tracking_events.append(dict(delivered_evt))

        # Billing records
        should_bill = order_status == "DELIVERED" or idx in (87, 88, 89)
        if should_bill:
            base_charge = (policy["base_rate"] + policy["rate_per_kg"] * weight_kg).quantize(
                Decimal("0.0001")
            )
            fuel_charge = (expected_cost - base_charge).quantize(Decimal("0.0001"))
            accessorial = Decimal("0.0000")

            if scenario == "INVOICE_OVERCHARGE":
                accessorial = Decimal("18.5000")
                expected_overcharge_exposure += accessorial

            billed_amount = (base_charge + fuel_charge + accessorial).quantize(
                Decimal("0.0001")
            )
            if scenario == "CANCELLED_ORDER":
                expected_cancelled_billing_exposure += billed_amount

            inv_date = (delivered_at or shipped_at) + timedelta(days=1)
            # Exercise mixed valid currency and date formats on billing rows
            billed_str = f"${billed_amount}" if idx == 11 else (f"USD {billed_amount}" if idx == 12 else str(billed_amount))
            currency_str = "usd" if idx == 12 else "USD"
            inv_date_str = inv_date.strftime("%m/%d/%Y %H:%M:%S") if idx == 10 else _iso(inv_date)

            inv_record = {
                "source_invoice_id": f"CINV-{invoice_seq:05d}",
                "invoice_number": f"INV-{2026000 + invoice_seq}",
                "carrier_code": carrier,
                "tracking_number": tracking_number,
                "source_order_id": source_order_id,
                "billed_amount": billed_str,
                "base_charge": str(base_charge),
                "fuel_surcharge": str(fuel_charge),
                "accessorial_charge": str(accessorial),
                "currency": currency_str,
                "invoice_date": inv_date_str,
                "due_date": _iso(inv_date + timedelta(days=30)),
            }
            billing_records.append(inv_record)
            invoice_seq += 1

            # 9a. Exact duplicate webhook invoices (orders 1, 2)
            if idx in (1, 2):
                billing_records.append(dict(inv_record))

            # 9b. Logical duplicate invoices (orders 96, 97)
            if scenario == "DUPLICATE_INVOICE_LOGICAL":
                dup_inv = dict(inv_record)
                dup_inv["source_invoice_id"] = f"CINV-{invoice_seq:05d}"
                dup_inv["invoice_number"] = f"INV-{2026000 + invoice_seq}"
                billing_records.append(dup_inv)
                expected_duplicate_invoice_exposure += billed_amount
                invoice_seq += 1

    # 16. Conflicting ERP order record for ORD-10100
    erp_orders.append(
        {
            "source_order_id": "ORD-10100",
            "tracking_number": "TRK-200100",
            "carrier_code": CARRIERS[99 % len(CARRIERS)],
            "customer_id": "CUST-1000",
            "customer_tier": "STANDARD",
            "service_level": "GROUND",
            "order_status": "DELIVERED",
            "origin_code": "JFK",
            "destination_code": "LAX",
            "weight_kg": "10.000",
            "expected_shipping_cost": "999.9900",
            "currency": "USD",
            "promised_delivery_at": _iso(BASE_TIME + timedelta(hours=72)),
            "shipped_at": _iso(BASE_TIME),
            "delivered_at": _iso(BASE_TIME + timedelta(hours=48)),
            "source_updated_at": _iso(BASE_TIME + timedelta(hours=49)),
            "_synthetic_scenario": "CONFLICTING_SOURCE_RECORD",
        }
    )

    # 13, 14, 15: Dirty ERP order records (malformed date, missing id, invalid amount)
    erp_orders.extend(
        [
            {
                "source_order_id": "ORD-BAD-DATE-01",
                "tracking_number": "TRK-BAD-DATE-01",
                "carrier_code": "FEDEX",
                "customer_id": "CUST-1001",
                "customer_tier": "STANDARD",
                "service_level": "GROUND",
                "order_status": "DELIVERED",
                "origin_code": "JFK",
                "destination_code": "ORD",
                "weight_kg": "5.000",
                "expected_shipping_cost": "17.8750",
                "currency": "USD",
                "promised_delivery_at": "not-a-valid-date",
                "shipped_at": _iso(BASE_TIME),
                "delivered_at": None,
                "source_updated_at": _iso(BASE_TIME),
                "_synthetic_scenario": "MALFORMED_DATE",
            },
            {
                "source_order_id": None,
                "tracking_number": "TRK-NO-ORD-ID",
                "carrier_code": "UPS",
                "customer_id": "CUST-1002",
                "customer_tier": "ENTERPRISE",
                "service_level": "EXPRESS",
                "order_status": "CREATED",
                "origin_code": "ORD",
                "destination_code": "DFW",
                "weight_kg": "4.000",
                "expected_shipping_cost": "33.3760",
                "currency": "USD",
                "promised_delivery_at": _iso(BASE_TIME + timedelta(hours=24)),
                "shipped_at": None,
                "delivered_at": None,
                "source_updated_at": _iso(BASE_TIME),
                "_synthetic_scenario": "MISSING_IDENTIFIER",
            },
            {
                "source_order_id": "ORD-BAD-AMT-01",
                "tracking_number": "TRK-BAD-AMT-01",
                "carrier_code": "DHL",
                "customer_id": "CUST-1003",
                "customer_tier": "STANDARD",
                "service_level": "GROUND",
                "order_status": "CREATED",
                "origin_code": "LAX",
                "destination_code": "SEA",
                "weight_kg": "3.000",
                "expected_shipping_cost": "-45.0000",
                "currency": "USD",
                "promised_delivery_at": _iso(BASE_TIME + timedelta(hours=96)),
                "shipped_at": None,
                "delivered_at": None,
                "source_updated_at": _iso(BASE_TIME),
                "_synthetic_scenario": "INVALID_AMOUNT",
            },
            {
                "source_order_id": "ORD-NO-CARRIER-01",
                "tracking_number": "TRK-NO-CARRIER-01",
                "carrier_code": None,
                "customer_id": "CUST-1004",
                "customer_tier": "STANDARD",
                "service_level": "GROUND",
                "order_status": "CREATED",
                "origin_code": "JFK",
                "destination_code": "ATL",
                "weight_kg": "4.000",
                "expected_shipping_cost": "16.9400",
                "currency": "USD",
                "promised_delivery_at": _iso(BASE_TIME + timedelta(hours=72)),
                "shipped_at": None,
                "delivered_at": None,
                "source_updated_at": _iso(BASE_TIME),
                "_synthetic_scenario": "MISSING_CARRIER_CODE",
            },
        ]
    )

    # Contradictory status: CANCELLED order ORD-10090 receives a DELIVERED tracking event
    tracking_events.append(
        {
            "source_event_id": f"EVT-{event_seq:05d}",
            "carrier_code": CARRIERS[89 % len(CARRIERS)],
            "tracking_number": "TRK-200090",
            "event_type": "DELIVERED",
            "event_timestamp": _iso(BASE_TIME + timedelta(hours=18)),
            "received_at": _iso(BASE_TIME + timedelta(hours=18, minutes=10)),
            "location_code": HUBS[(90 + 2) % len(HUBS)],
            "is_late_arrival": False,
            "is_out_of_order": False,
        }
    )
    event_seq += 1

    # 11. Orphan tracking events (4) + dirty tracking rows (4)
    for orphan_idx in range(1, 5):
        tracking_events.append(
            {
                "source_event_id": f"EVT-ORPHAN-{orphan_idx:03d}",
                "carrier_code": CARRIERS[orphan_idx % len(CARRIERS)],
                "tracking_number": f"TRK-ORPHAN-{orphan_idx:03d}",
                "event_type": "IN_TRANSIT",
                "event_timestamp": _iso(BASE_TIME + timedelta(hours=12)),
                "received_at": _iso(BASE_TIME + timedelta(hours=12, minutes=5)),
                "location_code": "ORD",
                "is_late_arrival": False,
                "is_out_of_order": False,
            }
        )

    tracking_events.extend(
        [
            {
                "source_event_id": "EVT-BAD-DATE-01",
                "carrier_code": "FEDEX",
                "tracking_number": "TRK-200001",
                "event_type": "IN_TRANSIT",
                "event_timestamp": "2026-99-99T00:00:00Z",
                "received_at": _iso(BASE_TIME),
                "location_code": "JFK",
            },
            {
                "source_event_id": "EVT-BAD-DATE-02",
                "carrier_code": "UPS",
                "tracking_number": "TRK-200002",
                "event_type": "DELIVERED",
                "event_timestamp": "invalid-timestamp",
                "received_at": _iso(BASE_TIME),
                "location_code": "DFW",
            },
            {
                "source_event_id": None,
                "carrier_code": "DHL",
                "tracking_number": "TRK-200003",
                "event_type": "PICKED_UP",
                "event_timestamp": _iso(BASE_TIME),
                "received_at": _iso(BASE_TIME),
                "location_code": "LAX",
            },
            {
                "source_event_id": "EVT-MISSING-TRK-01",
                "carrier_code": "FEDEX",
                "tracking_number": "",
                "event_type": "PICKED_UP",
                "event_timestamp": _iso(BASE_TIME),
                "received_at": _iso(BASE_TIME),
                "location_code": "ATL",
            },
        ]
    )

    # 12. Orphan invoices (4) + dirty billing rows (8)
    for orphan_inv_idx in range(1, 5):
        billing_records.append(
            {
                "source_invoice_id": f"CINV-ORPHAN-{orphan_inv_idx:03d}",
                "invoice_number": f"INV-ORPHAN-{orphan_inv_idx:03d}",
                "carrier_code": CARRIERS[orphan_inv_idx % len(CARRIERS)],
                "tracking_number": f"TRK-ORPHAN-INV-{orphan_inv_idx:03d}",
                "source_order_id": f"ORD-UNKNOWN-{orphan_inv_idx:03d}",
                "billed_amount": "42.0000",
                "base_charge": "38.0000",
                "fuel_surcharge": "4.0000",
                "accessorial_charge": "0.0000",
                "currency": "USD",
                "invoice_date": _iso(BASE_TIME + timedelta(days=3)),
                "due_date": _iso(BASE_TIME + timedelta(days=33)),
            }
        )

    billing_records.extend(
        [
            # Malformed dates (2)
            {
                "source_invoice_id": "CINV-BAD-DATE-01",
                "invoice_number": "INV-BAD-DATE-01",
                "carrier_code": "FEDEX",
                "tracking_number": "TRK-200001",
                "source_order_id": "ORD-10001",
                "billed_amount": "25.0000",
                "base_charge": "25.0000",
                "fuel_surcharge": "0.0000",
                "accessorial_charge": "0.0000",
                "currency": "USD",
                "invoice_date": "31/2026/99",
                "due_date": None,
            },
            {
                "source_invoice_id": "CINV-BAD-DATE-02",
                "invoice_number": "INV-BAD-DATE-02",
                "carrier_code": "UPS",
                "tracking_number": "TRK-200002",
                "source_order_id": "ORD-10002",
                "billed_amount": "25.0000",
                "base_charge": "25.0000",
                "fuel_surcharge": "0.0000",
                "accessorial_charge": "0.0000",
                "currency": "USD",
                "invoice_date": "not-a-date",
                "due_date": None,
            },
            # Missing required identifiers (2)
            {
                "source_invoice_id": None,
                "invoice_number": "INV-MISSING-ID-01",
                "carrier_code": "DHL",
                "tracking_number": "TRK-200003",
                "source_order_id": "ORD-10003",
                "billed_amount": "30.0000",
                "base_charge": "30.0000",
                "fuel_surcharge": "0.0000",
                "accessorial_charge": "0.0000",
                "currency": "USD",
                "invoice_date": _iso(BASE_TIME + timedelta(days=2)),
                "due_date": None,
            },
            {
                "source_invoice_id": "CINV-MISSING-TRK-01",
                "invoice_number": "INV-MISSING-TRK-01",
                "carrier_code": "FEDEX",
                "tracking_number": "",
                "source_order_id": "ORD-10004",
                "billed_amount": "30.0000",
                "base_charge": "30.0000",
                "fuel_surcharge": "0.0000",
                "accessorial_charge": "0.0000",
                "currency": "USD",
                "invoice_date": _iso(BASE_TIME + timedelta(days=2)),
                "due_date": None,
            },
            # Invalid amounts (2)
            {
                "source_invoice_id": "CINV-BAD-AMT-01",
                "invoice_number": "INV-BAD-AMT-01",
                "carrier_code": "UPS",
                "tracking_number": "TRK-200005",
                "source_order_id": "ORD-10005",
                "billed_amount": "-120.0000",
                "base_charge": "-120.0000",
                "fuel_surcharge": "0.0000",
                "accessorial_charge": "0.0000",
                "currency": "USD",
                "invoice_date": _iso(BASE_TIME + timedelta(days=2)),
                "due_date": None,
            },
            {
                "source_invoice_id": "CINV-BAD-AMT-02",
                "invoice_number": "INV-BAD-AMT-02",
                "carrier_code": "DHL",
                "tracking_number": "TRK-200006",
                "source_order_id": "ORD-10006",
                "billed_amount": "NaN-amount",
                "base_charge": "20.0000",
                "fuel_surcharge": "0.0000",
                "accessorial_charge": "0.0000",
                "currency": "USD",
                "invoice_date": _iso(BASE_TIME + timedelta(days=2)),
                "due_date": None,
            },
            # Conflicting source records (2): reuse existing CINV-00001 with different amount
            {
                "source_invoice_id": "CINV-00001",
                "invoice_number": "INV-2026001",
                "carrier_code": CARRIERS[0],
                "tracking_number": "TRK-200001",
                "source_order_id": "ORD-10001",
                "billed_amount": "888.8800",
                "base_charge": "888.8800",
                "fuel_surcharge": "0.0000",
                "accessorial_charge": "0.0000",
                "currency": "USD",
                "invoice_date": _iso(BASE_TIME + timedelta(days=2)),
                "due_date": None,
            },
            {
                "source_invoice_id": "CINV-00002",
                "invoice_number": "INV-2026002",
                "carrier_code": CARRIERS[1],
                "tracking_number": "TRK-200002",
                "source_order_id": "ORD-10002",
                "billed_amount": "777.7700",
                "base_charge": "777.7700",
                "fuel_surcharge": "0.0000",
                "accessorial_charge": "0.0000",
                "currency": "USD",
                "invoice_date": _iso(BASE_TIME + timedelta(days=2)),
                "due_date": None,
            },
        ]
    )

    total_known_exposure = (
        expected_overcharge_exposure
        + expected_sla_exposure
        + expected_cancelled_billing_exposure
        + expected_duplicate_invoice_exposure
        + Decimal("168.0000")  # 4 orphan invoices * 42.0000
    ).quantize(Decimal("0.0001"))

    manifest = {
        "dataset_name": "swiftship_phase1_synthetic",
        "is_synthetic": True,
        "random_seed": seed,
        "currency": "USD",
        "policy_count": len(ILLUSTRATIVE_DEMO_POLICIES),
        "source_counts": {
            "erp_orders": len(erp_orders),
            "carrier_tracking": len(tracking_events),
            "carrier_billing": len(billing_records),
            "total_source_records": len(erp_orders) + len(tracking_events) + len(billing_records),
        },
        "expected_outcomes": {
            "erp_orders": {"valid": 100, "duplicates": 0, "quarantined": 5},
            "carrier_tracking": {
                "valid": len(tracking_events) - 8,
                "duplicates": 4,
                "quarantined": 4,
            },
            "carrier_billing": {
                "valid": len(billing_records) - 10,
                "duplicates": 2,
                "quarantined": 8,
            },
            "expected_reconciliation_exceptions": {
                "INVOICE_OVERCHARGE": 8,
                "SLA_BREACH_ENTERPRISE": 8,
                "SLA_BREACH_STANDARD": 8,
                "STALLED_SHIPMENT": 5,
                "CANCELLED_ORDER_BILLED": 3,
                "DUPLICATE_INVOICE_LOGICAL": 2,
                "CONTRADICTORY_STATUS": 1,
                "ORPHAN_TRACKING_EVENT": 4,
                "ORPHAN_INVOICE": 4,
                "LATE_TRACKING_ARRIVAL": 1,
                "OUT_OF_ORDER_TRACKING": 1,
                "total": 45,
            },
        },
        "known_financial_exposures_usd": {
            "overcharge_exposure": str(expected_overcharge_exposure),
            "sla_penalty_exposure": str(expected_sla_exposure),
            "cancelled_order_billing_exposure": str(expected_cancelled_billing_exposure),
            "duplicate_invoice_exposure": str(expected_duplicate_invoice_exposure),
            "orphan_invoice_exposure": "168.0000",
            "total_known_exposure": str(total_known_exposure),
        },
    }

    (output_dir / "erp_orders.json").write_text(
        json.dumps(erp_orders, indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "carrier_tracking.json").write_text(
        json.dumps(tracking_events, indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "carrier_billing.json").write_text(
        json.dumps(billing_records, indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest
