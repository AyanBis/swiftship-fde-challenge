"""PostgreSQL integration tests for Phase 1 schema, constraints, precision, and seeding."""

from collections.abc import Generator
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import os

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    AuditLog,
    CarrierPolicy,
    FinancialImpact,
    IngestionBatch,
    Invoice,
    Order,
    QuarantineRecord,
    RawRecord,
    ReconciliationException,
    TrackingEvent,
)
from app.seed.generator import generate_synthetic_dataset
from app.seed.loader import load_seed_dataset, reset_database_tables

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship_test",
)


@pytest.fixture(scope="module")
def pg_engine():
    engine = create_engine(TEST_DB_URL)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(pg_engine) -> Generator[Session, None, None]:
    SessionLocal = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)
    with SessionLocal() as session:
        reset_database_tables(session)
        session.commit()
    with SessionLocal() as session:
        yield session
        session.rollback()


def _create_batch_and_raw(session: Session, *, source_system: str, batch_key: str, idx: int = 1) -> RawRecord:
    batch = IngestionBatch(
        batch_key=batch_key,
        source_system=source_system,
        file_name="test.json",
        file_sha256="a" * 64,
        status="COMPLETED",
        started_at=datetime.now(timezone.utc),
    )
    session.add(batch)
    session.flush()
    raw = RawRecord(
        batch_id=batch.id,
        source_system=source_system,
        source_record_id=f"SRC-{idx}",
        record_index=idx,
        payload_hash="b" * 64,
        raw_payload={"sample": True},
        ingestion_status="ACCEPTED",
    )
    session.add(raw)
    session.flush()
    return raw


def test_tracking_event_unique_constraint_enforced(db_session: Session) -> None:
    raw1 = _create_batch_and_raw(db_session, source_system="CARRIER_TRACKING", batch_key="b1", idx=1)
    raw2 = _create_batch_and_raw(db_session, source_system="CARRIER_TRACKING", batch_key="b2", idx=1)
    now = datetime.now(timezone.utc)

    db_session.add(
        TrackingEvent(
            raw_record_id=raw1.id,
            carrier_code="FEDEX",
            source_event_id="EVT-DUP-1",
            tracking_number="TRK-1",
            event_type="PICKED_UP",
            event_timestamp=now,
            received_at=now,
        )
    )
    db_session.flush()

    db_session.add(
        TrackingEvent(
            raw_record_id=raw2.id,
            carrier_code="FEDEX",
            source_event_id="EVT-DUP-1",
            tracking_number="TRK-1",
            event_type="PICKED_UP",
            event_timestamp=now,
            received_at=now,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_invoice_unique_constraint_enforced(db_session: Session) -> None:
    raw1 = _create_batch_and_raw(db_session, source_system="CARRIER_BILLING", batch_key="inv-b1", idx=1)
    raw2 = _create_batch_and_raw(db_session, source_system="CARRIER_BILLING", batch_key="inv-b2", idx=1)
    now = datetime.now(timezone.utc)

    db_session.add(
        Invoice(
            raw_record_id=raw1.id,
            carrier_code="UPS",
            source_invoice_id="CINV-DUP-1",
            invoice_number="INV-1",
            tracking_number="TRK-10",
            billed_amount=Decimal("42.1234"),
            base_charge=Decimal("40.0000"),
            fuel_surcharge=Decimal("2.1234"),
            accessorial_charge=Decimal("0.0000"),
            invoice_date=now,
        )
    )
    db_session.flush()

    db_session.add(
        Invoice(
            raw_record_id=raw2.id,
            carrier_code="UPS",
            source_invoice_id="CINV-DUP-1",
            invoice_number="INV-1",
            tracking_number="TRK-10",
            billed_amount=Decimal("42.1234"),
            base_charge=Decimal("40.0000"),
            fuel_surcharge=Decimal("2.1234"),
            accessorial_charge=Decimal("0.0000"),
            invoice_date=now,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_foreign_key_and_numeric_precision_and_tz(db_session: Session) -> None:
    raw = _create_batch_and_raw(db_session, source_system="ERP_ORDERS", batch_key="ord-b1", idx=1)
    promised = datetime(2026, 12, 15, 18, 30, 0, tzinfo=timezone.utc)
    order = Order(
        raw_record_id=raw.id,
        source_order_id="ORD-PREC-1",
        tracking_number="TRK-PREC-1",
        carrier_code="DHL",
        customer_id="CUST-1",
        customer_tier="ENTERPRISE",
        service_level="PRIORITY",
        order_status="DELIVERED",
        origin_code="JFK",
        destination_code="LAX",
        weight_kg=Decimal("12.345"),
        expected_shipping_cost=Decimal("59.5327"),
        currency="USD",
        promised_delivery_at=promised,
        source_updated_at=promised,
    )
    db_session.add(order)
    db_session.flush()
    db_session.expire_all()

    loaded = db_session.scalar(select(Order).where(Order.source_order_id == "ORD-PREC-1"))
    assert loaded is not None
    assert isinstance(loaded.expected_shipping_cost, Decimal)
    assert loaded.expected_shipping_cost == Decimal("59.5327")
    assert loaded.promised_delivery_at.tzinfo is not None

    # Verify financial_impacts unique impact_key prevents duplicate exposure
    exc = ReconciliationException(
        exception_key="RATE_OVERCHARGE:ORDER:ORD-PREC-1",
        exception_category="BILLING_OVERCHARGE",
        exception_code="RATE_OVERCHARGE",
        severity="HIGH",
        order_id=loaded.id,
        summary="Test overcharge",
        detected_at=promised,
    )
    db_session.add(exc)
    db_session.flush()

    db_session.add(
        FinancialImpact(
            impact_key="IMPACT:ORD-PREC-1:OVERCHARGE",
            exception_id=exc.id,
            order_id=loaded.id,
            impact_type="OVERCHARGE_EXPOSURE",
            expected_amount=Decimal("59.5327"),
            actual_amount=Decimal("78.0327"),
            exposure_amount=Decimal("18.5000"),
            calculation_notes="Exact decimal difference",
        )
    )
    db_session.flush()

    db_session.add(
        FinancialImpact(
            impact_key="IMPACT:ORD-PREC-1:OVERCHARGE",
            exception_id=exc.id,
            order_id=loaded.id,
            impact_type="OVERCHARGE_EXPOSURE",
            expected_amount=Decimal("59.5327"),
            actual_amount=Decimal("78.0327"),
            exposure_amount=Decimal("18.5000"),
            calculation_notes="Duplicate impact should fail",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_seed_reproducibility_and_rerun_safety(db_session: Session, tmp_path: Path) -> None:
    manifest1 = generate_synthetic_dataset(tmp_path / "run1")
    manifest2 = generate_synthetic_dataset(tmp_path / "run2")
    assert manifest1 == manifest2

    summary1 = load_seed_dataset(db_session, tmp_path / "run1")
    db_session.commit()
    assert summary1.policies_inserted == 6

    orders_count = db_session.scalar(select(func.count(Order.id)))
    tracking_count = db_session.scalar(select(func.count(TrackingEvent.id)))
    invoices_count = db_session.scalar(select(func.count(Invoice.id)))
    quarantine_count = db_session.scalar(select(func.count(QuarantineRecord.id)))
    raw_count = db_session.scalar(select(func.count(RawRecord.id)))
    audit_count = db_session.scalar(select(func.count(AuditLog.id)))

    assert orders_count == manifest1["expected_outcomes"]["erp_orders"]["valid"]
    assert tracking_count == manifest1["expected_outcomes"]["carrier_tracking"]["valid"]
    assert invoices_count == manifest1["expected_outcomes"]["carrier_billing"]["valid"]
    assert quarantine_count == (
        manifest1["expected_outcomes"]["erp_orders"]["quarantined"]
        + manifest1["expected_outcomes"]["carrier_tracking"]["quarantined"]
        + manifest1["expected_outcomes"]["carrier_billing"]["quarantined"]
    )
    assert raw_count == manifest1["source_counts"]["total_source_records"]
    assert audit_count == 1

    # Rerun must be a complete no-op
    summary2 = load_seed_dataset(db_session, tmp_path / "run1")
    db_session.commit()
    assert summary2.policies_inserted == 0
    assert all(b.skipped_existing for b in summary2.batches)
    assert db_session.scalar(select(func.count(Order.id))) == orders_count
    assert db_session.scalar(select(func.count(RawRecord.id))) == raw_count


def test_transaction_rollback_preserves_clean_state(pg_engine) -> None:
    SessionLocal = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)
    with SessionLocal() as session:
        initial_batches = session.scalar(select(func.count(IngestionBatch.id)))
        try:
            with session.begin_nested():
                session.add(
                    IngestionBatch(
                        batch_key="ROLLBACK_TEST_BATCH",
                        source_system="ERP_ORDERS",
                        file_name="rb.json",
                        file_sha256="c" * 64,
                        status="PENDING",
                        started_at=datetime.now(timezone.utc),
                    )
                )
                session.flush()
                raise RuntimeError("Simulated failure")
        except RuntimeError:
            pass
        assert session.scalar(select(func.count(IngestionBatch.id))) == initial_batches
