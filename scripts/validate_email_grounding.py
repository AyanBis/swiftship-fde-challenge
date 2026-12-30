#!/usr/bin/env python3
"""Validate that every ID, timestamp, and dollar figure in CUSTOMER_EMAILS.md matches PostgreSQL."""

import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.database.session import get_session_factory  # noqa: E402
from app.models import FinancialImpact, Invoice, Order, TrackingEvent  # noqa: E402


def validate_emails(email_path: Path) -> list[str]:
    text = email_path.read_text(encoding="utf-8")
    errors: list[str] = []

    order_ids = sorted(set(re.findall(r"\bORD-\d+\b", text)))
    invoice_ids = sorted(set(re.findall(r"\bCINV-\d+\b", text)))
    invoice_nums = sorted(set(re.findall(r"\bINV-\d+\b", text)))
    tracking_nums = sorted(set(re.findall(r"\bTRK-\d+\b", text)))
    event_ids = sorted(set(re.findall(r"\bEVT-\d+\b", text)))
    timestamps = sorted(
        set(re.findall(r"\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00\b", text))
    )
    dollar_strs = sorted(set(re.findall(r"\$(\d[\d,]*\.\d+)", text)))

    sf = get_session_factory()
    with sf() as db:
        db_orders = {o.source_order_id: o for o in db.scalars(select(Order)).all()}
        db_invoices_by_id = {
            i.source_invoice_id: i for i in db.scalars(select(Invoice)).all()
        }
        db_invoices_by_num = {
            i.invoice_number: i for i in db.scalars(select(Invoice)).all()
        }
        db_events = {
            e.source_event_id: e for e in db.scalars(select(TrackingEvent)).all()
        }
        db_impacts = db.scalars(select(FinancialImpact)).all()

        for oid in order_ids:
            if oid not in db_orders:
                errors.append(f"Order ID {oid} not found in database.")
        for cid in invoice_ids:
            if cid not in db_invoices_by_id:
                errors.append(f"Source invoice ID {cid} not found in database.")
        for inum in invoice_nums:
            if inum not in db_invoices_by_num:
                errors.append(f"Invoice number {inum} not found in database.")
        for trk in tracking_nums:
            if not any(o.tracking_number == trk for o in db_orders.values()):
                errors.append(f"Tracking number {trk} not found in database.")
        for eid in event_ids:
            if eid not in db_events:
                errors.append(f"Tracking event ID {eid} not found in database.")

        known_timestamps: set[datetime] = set()
        for o in db_orders.values():
            known_timestamps.add(o.promised_delivery_at)
            if o.delivered_at:
                known_timestamps.add(o.delivered_at)
        for e in db_events.values():
            known_timestamps.add(e.event_timestamp)

        for ts_str in timestamps:
            dt = datetime.fromisoformat(ts_str)
            if dt not in known_timestamps:
                errors.append(f"Timestamp {ts_str} does not match any persisted order/event timestamp.")

        known_amounts: set[Decimal] = set()
        for o in db_orders.values():
            known_amounts.add(o.expected_shipping_cost)
        for i in db_invoices_by_id.values():
            known_amounts.add(i.billed_amount)
        for imp in db_impacts:
            known_amounts.add(imp.exposure_amount)

        for amt_str in dollar_strs:
            dec = Decimal(amt_str.replace(",", ""))
            if dec not in known_amounts:
                errors.append(f"Dollar figure ${amt_str} does not match any persisted DB amount.")

    return errors


def main() -> None:
    email_path = ROOT_DIR / "docs" / "CUSTOMER_EMAILS.md"
    errors = validate_emails(email_path)
    if errors:
        for err in errors:
            print(f"GROUNDING ERROR: {err}", file=sys.stderr)
        raise SystemExit(1)
    print("GROUNDING PASSED: All IDs, timestamps, and dollar amounts in docs/CUSTOMER_EMAILS.md match PostgreSQL.")


if __name__ == "__main__":
    main()
