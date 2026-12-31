"""Edge-case and throughput tests for Release 2 Milestone 2 (chunked ingestion) & Milestone 3 (lean API)."""

import csv
import io
import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.database.session import reset_db_engine
from app.ingestion.pipeline import ingest_source_bytes
from app.models.ingestion import QuarantineRecord, RawRecord
from app.reconciliation.engine import run_reconciliation
from app.seed.loader import (
    load_seed_dataset,
    reset_database_tables,
    seed_illustrative_policies,
)
from main import create_app

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship_test",
)


@pytest.fixture()
def m2_engine(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", TEST_DB_URL)
    monkeypatch.setenv("APP_ENV", "test")
    reset_db_engine()
    engine = create_engine(TEST_DB_URL)
    yield engine
    engine.dispose()
    reset_db_engine()


def test_chunked_1000_row_ingestion_query_bound_and_edge_cases(m2_engine) -> None:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "order_id",
            "customer_id",
            "customer_tier",
            "carrier_code",
            "service_level",
            "origin_code",
            "destination_code",
            "tracking_number",
            "order_status",
            "weight_kg",
            "expected_shipping_cost",
            "order_date",
            "promised_delivery_at",
            "shipped_at",
        ]
    )
    # 1,000 rows: 2 chunks of 500, including intra-batch duplicates & quarantined rows
    for i in range(1000):
        # Every 50th row is an exact duplicate of row i-1; every 100th row has invalid weight
        if i % 100 == 99:
            row_idx = i
            oid = f"M2-ORD-{i}"
            trk = f"M2-TRK-{i}"
            wt = "INVALID_WT"
        elif i > 0 and i % 50 == 49:
            row_idx = i - 1
            oid = f"M2-ORD-{row_idx}"
            trk = f"M2-TRK-{row_idx}"
            wt = "4.50"
        else:
            row_idx = i
            oid = f"M2-ORD-{i}"
            trk = f"M2-TRK-{i}"
            wt = "4.50"
        w.writerow(
            [
                oid,
                f"CUST-{row_idx % 20}",
                "ENTERPRISE" if row_idx % 3 == 0 else "STANDARD",
                ["UPS", "FEDEX", "DHL"][row_idx % 3],
                "EXPRESS",
                "JFK",
                "LAX",
                trk,
                "DISPATCHED",
                wt,
                "25.00",
                "2026-12-01T10:00:00Z",
                "2026-12-08T12:00:00Z",
                "2026-12-05T10:00:00Z",
            ]
        )

    queries: list[str] = []

    @event.listens_for(m2_engine, "before_cursor_execute")
    def _cnt(_conn, _cur, stmt, _params, _ctx, _many):
        queries.append(stmt.split()[0].upper())

    with Session(m2_engine) as s:
        reset_database_tables(s)
        seed_illustrative_policies(s)
        s.commit()

        queries.clear()
        out = ingest_source_bytes(
            s,
            source_system="ERP_ORDERS",
            filename="erp_1000.csv",
            content=buf.getvalue().encode("utf-8"),
        )
        s.commit()

        assert out.batch.total_records == 1000
        assert out.batch.valid_records == 980
        assert out.batch.duplicate_records == 10
        assert out.batch.quarantined_records == 10
        assert out.batch.status == "COMPLETED_WITH_ERRORS"
        # Down from ~7,111 queries to <= 40 queries (observed 33)!
        assert len(queries) <= 40

        # Verify conflicting update in a subsequent batch triggers CONFLICT quarantine
        conflict_csv = (
            "order_id,customer_id,customer_tier,carrier_code,service_level,origin_code,destination_code,"
            "tracking_number,order_status,weight_kg,expected_shipping_cost,order_date,promised_delivery_at,shipped_at\n"
            "M2-ORD-0,CUST-0,ENTERPRISE,UPS,EXPRESS,JFK,LAX,M2-TRK-0,CANCELLED,9.99,99.00,2026-12-01T10:00:00Z,2026-12-08T12:00:00Z,2026-12-05T10:00:00Z\n"
        ).encode("utf-8")
        out2 = ingest_source_bytes(
            s,
            source_system="ERP_ORDERS",
            filename="erp_conflict.csv",
            content=conflict_csv,
        )
        s.commit()
        assert out2.batch.quarantined_records == 1
        q_row = s.scalars(
            select(QuarantineRecord).where(QuarantineRecord.batch_id == out2.batch.id)
        ).one()
        assert q_row.failure_code == "CONFLICTING_RECORD"


def test_lean_exceptions_api_search_and_exposure_sort(m2_engine) -> None:
    with Session(m2_engine) as s:
        reset_database_tables(s)
        seed_illustrative_policies(s)
        load_seed_dataset(s, Path("../data/seed"))
        s.flush()
        run_reconciliation(
            s, reference_time=datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc)
        )
        s.commit()

    client = TestClient(create_app())

    # Default list omits evidence_json
    r_lean = client.get("/api/v1/reconciliation/exceptions?limit=50")
    assert r_lean.status_code == 200
    items_lean = r_lean.json()["items"]
    assert len(items_lean) == 48
    assert all(item["evidence_json"] == {} for item in items_lean)

    # include_evidence=true returns populated evidence_json
    r_full = client.get("/api/v1/reconciliation/exceptions?limit=5&include_evidence=true")
    assert r_full.status_code == 200
    assert any(bool(item["evidence_json"]) for item in r_full.json()["items"])

    # Server-side exposure sort (desc vs asc)
    r_desc = client.get("/api/v1/reconciliation/exceptions?sort_by=exposure_desc&limit=10")
    exps_desc = [
        Decimal(i["financial_impacts"][0]["exposure_amount"]) if i["financial_impacts"] else Decimal("0")
        for i in r_desc.json()["items"]
    ]
    assert exps_desc == sorted(exps_desc, reverse=True)

    # Server-side q search
    r_search = client.get("/api/v1/reconciliation/exceptions?q=ORPHAN_INVOICE")
    assert r_search.status_code == 200
    assert r_search.json()["total"] >= 1
    assert all("ORPHAN_INVOICE" in i["exception_code"] or "ORPHAN_INVOICE" in i["exception_key"] for i in r_search.json()["items"])
