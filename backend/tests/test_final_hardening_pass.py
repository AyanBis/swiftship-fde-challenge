"""Final hardening test suite covering 10k ingestion, complete server-side filters,
financial/operational edge cases, and security/abuse controls."""

import csv
import io
import os
import time
import tracemalloc
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from app.database.session import reset_db_engine
from app.ingestion.pipeline import ingest_source_bytes
from app.models.ingestion import QuarantineRecord, RawRecord
from app.models.logistics import Invoice, Order, TrackingEvent
from app.models.reconciliation import FinancialImpact, ReconciliationException
from app.reconciliation.engine import run_reconciliation
from app.reconciliation.intelligence import build_financial_summary
from app.diagnostics.control_tower import build_control_tower_summary
from app.seed.loader import load_seed_dataset, reset_database_tables, seed_illustrative_policies
from main import create_app

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship_test",
)


@pytest.fixture()
def hardening_engine(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", TEST_DB_URL)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("ADMIN_API_KEY", "hardening-test-key")
    reset_db_engine()
    engine = create_engine(TEST_DB_URL)
    yield engine
    engine.dispose()
    reset_db_engine()


def test_complete_server_side_filters_pagination_and_empty_results(hardening_engine) -> None:
    with Session(hardening_engine) as s:
        reset_database_tables(s)
        seed_illustrative_policies(s)
        load_seed_dataset(s, Path(__file__).resolve().parents[2] / "data" / "seed")
        s.commit()
        run_reconciliation(s, reference_time=datetime(2026, 12, 10, tzinfo=timezone.utc))
        s.commit()

    app = create_app()
    with TestClient(app) as client:
        # Individual filters: carrier, tier, category, status
        for param, val in [
            ("carrier_code", "UPS"),
            ("customer_tier", "ENTERPRISE"),
            ("exception_category", "SLA_BREACH"),
            ("status", "OPEN"),
        ]:
            r = client.get(f"/api/v1/reconciliation/exceptions?{param}={val}")
            assert r.status_code == 200
            data = r.json()
            assert data["total"] > 0
            for item in data["items"]:
                if param == "carrier_code":
                    assert item["carrier_code"] == "UPS"
                elif param == "customer_tier":
                    assert item["customer_tier"] == "ENTERPRISE"
                elif param == "exception_category":
                    assert item["exception_category"] == "SLA_BREACH"
                elif param == "status":
                    assert item["status"] == "OPEN"

        # Combined filters
        comb = client.get(
            "/api/v1/reconciliation/exceptions"
            "?carrier_code=UPS&customer_tier=ENTERPRISE&exception_category=SLA_BREACH&status=OPEN"
        )
        assert comb.status_code == 200
        comb_data = comb.json()
        for item in comb_data["items"]:
            assert item["carrier_code"] == "UPS"
            assert item["customer_tier"] == "ENTERPRISE"
            assert item["exception_category"] == "SLA_BREACH"
            assert item["status"] == "OPEN"

        # Pagination boundaries
        p1 = client.get("/api/v1/reconciliation/exceptions?limit=10&offset=0").json()
        p2 = client.get("/api/v1/reconciliation/exceptions?limit=10&offset=10").json()
        assert len(p1["items"]) == 10
        assert len(p2["items"]) == 10
        assert {x["id"] for x in p1["items"]}.isdisjoint({x["id"] for x in p2["items"]})

        # Beyond-end offset returns empty items with accurate total
        beyond = client.get("/api/v1/reconciliation/exceptions?limit=50&offset=500").json()
        assert beyond["total"] == 48
        assert beyond["items"] == []

        # Empty search result
        empty = client.get("/api/v1/reconciliation/exceptions?q=NONEXISTENT_ORDER_XYZ_999").json()
        assert empty["total"] == 0
        assert empty["items"] == []


def test_ingestion_10000_records_throughput_memory_and_accuracy(hardening_engine) -> None:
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
    # 10,000 rows: 100 quarantined (i % 100 == 99), 100 duplicates (i % 100 == 49), 9,800 valid
    for i in range(10_000):
        if i % 100 == 99:
            row_idx, oid, trk, wt = i, f"H10K-ORD-{i}", f"H10K-TRK-{i}", "BAD_WT"
        elif i % 100 == 49:
            row_idx = i - 1
            oid, trk, wt = f"H10K-ORD-{row_idx}", f"H10K-TRK-{row_idx}", "3.25"
        else:
            row_idx, oid, trk, wt = i, f"H10K-ORD-{i}", f"H10K-TRK-{i}", "3.25"
        w.writerow(
            [
                oid,
                f"CUST-{row_idx % 50}",
                "ENTERPRISE" if row_idx % 4 == 0 else "STANDARD",
                ["UPS", "FEDEX", "DHL"][row_idx % 3],
                "EXPRESS",
                "JFK",
                "LAX",
                trk,
                "DISPATCHED",
                wt,
                "22.50",
                "2026-12-01T10:00:00Z",
                "2026-12-08T12:00:00Z",
                "2026-12-05T10:00:00Z",
            ]
        )

    payload_bytes = buf.getvalue().encode("utf-8")
    queries: list[str] = []

    @event.listens_for(hardening_engine, "before_cursor_execute")
    def _count_queries(conn, cursor, statement, parameters, context, executemany):
        queries.append(statement.strip().split()[0].upper())

    tracemalloc.start()
    t0 = time.perf_counter()
    with Session(hardening_engine) as s:
        reset_database_tables(s)
        s.commit()
        queries.clear()
        out = ingest_source_bytes(
            s,
            source_system="ERP_ORDERS",
            filename="erp_10000.csv",
            content=payload_bytes,
        )
        s.commit()
        elapsed_s = time.perf_counter() - t0
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        assert out.batch.total_records == 10_000
        assert out.batch.valid_records == 9_800
        assert out.batch.duplicate_records == 100
        assert out.batch.quarantined_records == 100
        assert out.batch.status == "COMPLETED_WITH_ERRORS"
        assert len(queries) <= 200
        assert elapsed_s < 120.0
        assert peak_bytes < 256 * 1024 * 1024
        print(
            f"[10k-INGESTION] queries={len(queries)} elapsed={elapsed_s:.3f}s "
            f"peak_mb={peak_bytes / (1024 * 1024):.2f}MB"
        )

    with Session(hardening_engine) as s:
        assert s.scalar(select(func.count(Order.id))) == 9_800
        assert s.scalar(select(func.count(RawRecord.id))) == 10_000
        assert s.scalar(select(func.count(QuarantineRecord.id))) == 100


def test_financial_and_operational_edge_cases(hardening_engine) -> None:
    with Session(hardening_engine) as s:
        reset_database_tables(s)
        seed_illustrative_policies(s)
        s.commit()

        # 1. ERP order with timezone boundary (+05:30) and USD cost
        erp_csv = (
            "order_id,customer_id,customer_tier,carrier_code,service_level,origin_code,destination_code,"
            "tracking_number,order_status,weight_kg,expected_shipping_cost,order_date,promised_delivery_at,shipped_at\n"
            "EDGE-ORD-1,CUST-1,ENTERPRISE,UPS,EXPRESS,JFK,LAX,EDGE-TRK-1,DELIVERED,2.0,25.00,"
            "2026-12-01T10:00:00+05:30,2026-12-05T12:00:00Z,2026-12-02T10:00:00Z\n"
            "EDGE-ORD-2,CUST-2,STANDARD,FEDEX,GROUND,ORD,DFW,EDGE-TRK-2,DELIVERED,2.0,20.00,"
            "2026-12-01T10:00:00Z,2026-12-06T12:00:00Z,2026-12-02T10:00:00Z\n"
        ).encode("utf-8")
        ingest_source_bytes(s, source_system="ERP_ORDERS", filename="edge_erp.csv", content=erp_csv)

        # 2. Tracking events: duplicate event + out-of-order late arrival
        trk_json = (
            '['
            '{"carrier_code":"UPS","source_event_id":"EVT-1","tracking_number":"EDGE-TRK-1","event_type":"DELIVERED","event_timestamp":"2026-12-05T11:30:00Z","received_at":"2026-12-06T00:00:00Z"},'
            '{"carrier_code":"UPS","source_event_id":"EVT-1","tracking_number":"EDGE-TRK-1","event_type":"DELIVERED","event_timestamp":"2026-12-05T11:30:00Z","received_at":"2026-12-06T00:00:00Z"},'
            '{"carrier_code":"FEDEX","source_event_id":"EVT-2","tracking_number":"EDGE-TRK-2","event_type":"DELIVERED","event_timestamp":"2026-12-07T15:00:00Z","received_at":"2026-12-07T15:05:00Z"}'
            ']'
        ).encode("utf-8")
        trk_out = ingest_source_bytes(s, source_system="CARRIER_TRACKING", filename="edge_trk.json", content=trk_json)
        assert trk_out.batch.valid_records == 2
        assert trk_out.batch.duplicate_records == 1

        # 3. Billing: missing FX rate (ZZZ), negative credit (-15.00), zero-value invoice (0.00), and duplicate invoice
        inv_json = (
            '['
            '{"carrier_code":"UPS","source_invoice_id":"INV-ZERO","tracking_number":"EDGE-TRK-1","source_order_id":"EDGE-ORD-1","billed_amount":"0.00","currency":"USD","invoice_date":"2026-12-06T00:00:00Z"},'
            '{"carrier_code":"FEDEX","source_invoice_id":"INV-P1","tracking_number":"EDGE-TRK-2","source_order_id":"EDGE-ORD-2","billed_amount":"20.00","currency":"USD","invoice_date":"2026-12-08T00:00:00Z"},'
            '{"carrier_code":"FEDEX","source_invoice_id":"INV-P2","tracking_number":"EDGE-TRK-2","source_order_id":"EDGE-ORD-2","billed_amount":"20.00","currency":"USD","invoice_date":"2026-12-08T01:00:00Z"},'
            '{"carrier_code":"UPS","source_invoice_id":"INV-BADFX","tracking_number":"EDGE-TRK-1","billed_amount":"50.00","currency":"ZZZ","invoice_date":"2026-12-08T00:00:00Z"},'
            '{"carrier_code":"UPS","source_invoice_id":"INV-NEG","tracking_number":"EDGE-TRK-1","billed_amount":"-15.00","currency":"USD","invoice_date":"2026-12-08T00:00:00Z"}'
            ']'
        ).encode("utf-8")
        inv_out = ingest_source_bytes(s, source_system="CARRIER_BILLING", filename="edge_inv.json", content=inv_json)
        assert inv_out.batch.valid_records == 3
        assert inv_out.batch.quarantined_records == 2

        # Run reconciliation twice -> idempotent totals
        r1 = run_reconciliation(s, reference_time=datetime(2026, 12, 10, tzinfo=timezone.utc))
        s.commit()
        sum1 = build_financial_summary(s)["total_exposure_usd"]

        # Resolve one exception, re-run reconciliation, verify resolved state preserved and identified exposure unchanged
        exc = s.scalar(select(ReconciliationException).limit(1))
        assert exc is not None
        exc.status = "RESOLVED"
        exc.resolved_at = datetime(2026, 12, 10, tzinfo=timezone.utc)
        s.commit()

        r2 = run_reconciliation(s, reference_time=datetime(2026, 12, 10, tzinfo=timezone.utc))
        s.commit()
        sum2 = build_financial_summary(s)["total_exposure_usd"]
        ct = build_control_tower_summary(s)

        assert Decimal(sum1) == Decimal(sum2)
        assert r2.exceptions_created == 0
        assert Decimal(ct["cumulative_identified_exposure_usd"]) == Decimal(sum1)
        assert Decimal(ct["resolved_exposure_usd"]) > Decimal("0.0000")
        assert Decimal(ct["outstanding_unresolved_exposure_usd"]) < Decimal(ct["cumulative_identified_exposure_usd"])


def test_security_abuse_sqli_malformed_and_error_redaction(hardening_engine) -> None:
    with Session(hardening_engine) as s:
        reset_database_tables(s)
        seed_illustrative_policies(s)
        load_seed_dataset(s, Path(__file__).resolve().parents[2] / "data" / "seed")
        s.commit()

    app = create_app()
    with TestClient(app) as client:
        # 1. Invalid operator credential rejected
        bad_auth = client.post(
            "/api/v1/reconciliation/run",
            headers={"X-API-Key": "invalid-operator-key"},
        )
        assert bad_auth.status_code in (401, 403)
        body_text = bad_auth.text.lower()
        assert "postgresql://" not in body_text
        assert "traceback" not in body_text

        # 2. SQL injection attempt in search parameter is safely parameterized
        sqli = client.get("/api/v1/reconciliation/exceptions?q=%27%3B%20DROP%20TABLE%20orders%3B%20--")
        assert sqli.status_code == 200
        assert sqli.json()["total"] == 0

        # 3. Malformed JSON upload rejected cleanly without stack trace
        bad_json = client.post(
            "/api/v1/ingestion/upload",
            headers={"X-API-Key": "hardening-test-key"},
            data={"source_system": "CARRIER_TRACKING"},
            files={"file": ("broken.json", b"{not valid json", "application/json")},
        )
        assert bad_json.status_code in (400, 422)
        assert "traceback" not in bad_json.text.lower()
        assert "swiftship_local_dev" not in bad_json.text

        # 4. Oversized upload (> 4 MB) rejected with 413
        oversized = client.post(
            "/api/v1/ingestion/upload",
            headers={"X-API-Key": "hardening-test-key"},
            data={"source_system": "ERP_ORDERS"},
            files={"file": ("huge.csv", b"a" * (4 * 1024 * 1024 + 1024), "text/csv")},
        )
        assert oversized.status_code == 413
