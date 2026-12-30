"""Assignment alignment tests verifying Part A & Part B prerequisites in PostgreSQL."""

import os
from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    CarrierPolicy,
    Invoice,
    Order,
    QuarantineRecord,
    RawRecord,
    TrackingEvent,
)
from app.seed.generator import generate_synthetic_dataset
from app.seed.loader import load_seed_dataset, reset_database_tables
from app.seed.policies import compute_expected_shipping_cost

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship_test",
)


@pytest.fixture(scope="module")
def seeded_session(tmp_path_factory) -> Generator[Session, None, None]:
    engine = create_engine(TEST_DB_URL)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    seed_dir: Path = tmp_path_factory.mktemp("seed_align")
    generate_synthetic_dataset(seed_dir)

    with SessionLocal() as session:
        reset_database_tables(session)
        load_seed_dataset(session, seed_dir)
        session.commit()

    with SessionLocal() as session:
        yield session
    engine.dispose()


def test_part_a_minimum_volume_and_mixed_formats(seeded_session: Session) -> None:
    orders_count = seeded_session.scalar(select(func.count(Order.id)))
    tracking_count = seeded_session.scalar(select(func.count(TrackingEvent.id)))
    invoices_count = seeded_session.scalar(select(func.count(Invoice.id)))

    assert orders_count is not None and orders_count >= 50
    assert tracking_count is not None and tracking_count >= 150
    assert invoices_count is not None and invoices_count >= 50

    # Mixed date formats parsed into UTC TIMESTAMPTZ
    for oid in ("ORD-10010", "ORD-10011", "ORD-10012"):
        order = seeded_session.scalar(select(Order).where(Order.source_order_id == oid))
        assert order is not None
        assert order.promised_delivery_at.tzinfo is not None

    # Mixed currency & amount formats normalized cleanly
    ord13 = seeded_session.scalar(select(Order).where(Order.source_order_id == "ORD-10013"))
    assert ord13 is not None and ord13.currency == "USD"

    inv11 = seeded_session.scalar(
        select(Invoice).where(Invoice.source_invoice_id == "CINV-00011")
    )
    inv12 = seeded_session.scalar(
        select(Invoice).where(Invoice.source_invoice_id == "CINV-00012")
    )
    assert inv11 is not None and inv11.billed_amount > Decimal("0")
    assert inv12 is not None and inv12.currency == "USD"


def test_part_a_quarantine_reasons_and_missing_carrier_code(
    seeded_session: Session,
) -> None:
    quarantined = seeded_session.scalars(select(QuarantineRecord)).all()
    assert len(quarantined) == 17
    codes = {q.failure_code for q in quarantined}
    assert codes == {
        "MALFORMED_DATE",
        "MISSING_IDENTIFIER",
        "INVALID_AMOUNT",
        "CONFLICTING_RECORD",
    }

    missing_carrier = seeded_session.scalar(
        select(QuarantineRecord).where(
            QuarantineRecord.source_record_id == "ORD-NO-CARRIER-01"
        )
    )
    assert missing_carrier is not None
    assert missing_carrier.failure_code == "MISSING_IDENTIFIER"
    assert "carrier_code" in missing_carrier.failure_reason


def test_part_b_exception_prerequisites_queryable(seeded_session: Session) -> None:
    # 1. SLA breaches (Enterprise vs Standard)
    ent_breaches = seeded_session.scalars(
        select(Order).where(
            Order.customer_tier == "ENTERPRISE",
            Order.delivered_at > Order.promised_delivery_at,
        )
    ).all()
    std_breaches = seeded_session.scalars(
        select(Order).where(
            Order.customer_tier == "STANDARD",
            Order.delivered_at > Order.promised_delivery_at,
        )
    ).all()
    assert len(ent_breaches) == 8
    assert len(std_breaches) == 8

    # 2. Stalled shipments (>48h without tracking update while in transit)
    eval_time = datetime(2026, 12, 10, 0, 0, 0, tzinfo=timezone.utc)
    stalled_rows = seeded_session.execute(
        select(Order.source_order_id, func.max(TrackingEvent.event_timestamp))
        .join(TrackingEvent, TrackingEvent.order_id == Order.id)
        .where(Order.order_status == "DISPATCHED")
        .group_by(Order.id, Order.source_order_id)
    ).all()
    assert len(stalled_rows) == 5
    for _, last_evt_ts in stalled_rows:
        assert (eval_time - last_evt_ts) > timedelta(hours=48)

    # 3. Contradictory status (CANCELLED order with DELIVERED tracking event)
    contradictory = seeded_session.execute(
        select(Order.source_order_id, TrackingEvent.event_type)
        .join(TrackingEvent, TrackingEvent.order_id == Order.id)
        .where(Order.order_status == "CANCELLED", TrackingEvent.event_type == "DELIVERED")
    ).all()
    assert len(contradictory) == 1
    assert contradictory[0][0] == "ORD-10090"

    # 4. Logical duplicate invoices vs webhook duplicates
    dup_order_counts = seeded_session.execute(
        select(Invoice.order_id, func.count(Invoice.id))
        .where(Invoice.order_id.is_not(None))
        .group_by(Invoice.order_id)
        .having(func.count(Invoice.id) > 1)
    ).all()
    assert len(dup_order_counts) == 2

    dup_webhooks = seeded_session.scalar(
        select(func.count(RawRecord.id)).where(RawRecord.ingestion_status == "DUPLICATE")
    )
    assert dup_webhooks == 6

    # 5. Orphan tracking and orphan invoices
    orphan_tracking = seeded_session.scalar(
        select(func.count(TrackingEvent.id)).where(TrackingEvent.order_id.is_(None))
    )
    orphan_invoices = seeded_session.scalar(
        select(func.count(Invoice.id)).where(Invoice.order_id.is_(None))
    )
    assert orphan_tracking == 4
    assert orphan_invoices == 4


def test_independent_decimal_exposure_reconciliation(seeded_session: Session) -> None:
    policies = {
        (p.carrier_code, p.customer_tier): p
        for p in seeded_session.scalars(select(CarrierPolicy)).all()
    }
    orders = seeded_session.scalars(select(Order)).all()
    invoices = seeded_session.scalars(select(Invoice)).all()

    sla_exposure = Decimal("0.0000")
    for o in orders:
        if o.delivered_at and o.delivered_at > o.promised_delivery_at:
            sla_exposure += policies[(o.carrier_code, o.customer_tier)].sla_penalty_amount

    overcharge_exposure = Decimal("0.0000")
    cancelled_exposure = Decimal("0.0000")
    duplicate_exposure = Decimal("0.0000")
    orphan_exposure = Decimal("0.0000")

    order_by_id = {o.id: o for o in orders}
    seen_orders_billed: set = set()
    for inv in sorted(invoices, key=lambda i: i.source_invoice_id):
        if inv.order_id is None:
            orphan_exposure += inv.billed_amount
            continue
        o = order_by_id[inv.order_id]
        if o.order_status == "CANCELLED":
            cancelled_exposure += inv.billed_amount
            continue
        if o.id in seen_orders_billed:
            duplicate_exposure += inv.billed_amount
            continue
        seen_orders_billed.add(o.id)

        policy = policies[(o.carrier_code, o.customer_tier)]
        expected = compute_expected_shipping_cost(
            {
                "base_rate": policy.base_rate,
                "rate_per_kg": policy.rate_per_kg,
                "fuel_surcharge_pct": policy.fuel_surcharge_pct,
            },
            o.weight_kg,
        )
        delta = inv.billed_amount - expected
        if delta > policy.invoice_tolerance_abs:
            overcharge_exposure += delta

    total = (
        sla_exposure
        + overcharge_exposure
        + cancelled_exposure
        + duplicate_exposure
        + orphan_exposure
    ).quantize(Decimal("0.0001"))

    assert sla_exposure == Decimal("565.0000")
    assert overcharge_exposure == Decimal("148.0000")
    assert cancelled_exposure == Decimal("106.1277")
    assert duplicate_exposure == Decimal("89.6803")
    assert orphan_exposure == Decimal("168.0000")
    assert total == Decimal("1076.8080")
