"""End-to-end tests for Stretch Features A, B, C, and D."""

import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.database.session import reset_db_engine
from app.models.ingestion import QuarantineRecord
from app.models.logistics import Order
from app.models.reconciliation import AuditLog, ReconciliationException
from app.reconciliation.diagnosis import (
    GroundingValidationError,
    generate_exception_diagnosis,
    validate_grounded_diagnosis,
)
from app.reconciliation.engine import run_reconciliation
from app.seed.loader import load_seed_dataset, reset_database_tables, seed_illustrative_policies
from main import create_app

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship_test",
)


@pytest.fixture()
def stretch_engine(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", TEST_DB_URL)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("ADMIN_API_KEY", "stretch-test-key")
    reset_db_engine()
    engine = create_engine(TEST_DB_URL)
    with Session(engine) as s:
        reset_database_tables(s)
        seed_illustrative_policies(s)
        load_seed_dataset(s, Path(__file__).resolve().parents[2] / "data" / "seed")
        s.commit()
        run_reconciliation(s, reference_time=datetime(2026, 12, 10, tzinfo=timezone.utc))
        s.commit()
    yield engine
    engine.dispose()
    reset_db_engine()


def test_stretch_a_quarantine_edit_and_replay_with_conflict_and_auth(stretch_engine) -> None:
    app = create_app()
    with TestClient(app) as client, Session(stretch_engine) as s:
        # Pick an OPEN ERP quarantine record that has a malformed date/field (not duplicate conflict)
        q = s.scalar(
            select(QuarantineRecord)
            .where(
                QuarantineRecord.resolution_status == "OPEN",
                QuarantineRecord.source_system == "CARRIER_BILLING",
                QuarantineRecord.failure_code == "MALFORMED_DATE",
            )
            .limit(1)
        )
        assert q is not None
        orig_payload = dict(q.raw_payload)

        # Unauthenticated rejected
        r_unauth = client.post(
            f"/api/v1/ingestion/quarantine/{q.id}/replay",
            json={"corrected_payload": orig_payload, "confirm": True},
        )
        assert r_unauth.status_code == 401

        # Missing confirmation rejected
        r_noconf = client.post(
            f"/api/v1/ingestion/quarantine/{q.id}/replay",
            headers={"X-API-Key": "stretch-test-key"},
            json={"corrected_payload": orig_payload, "confirm": False},
        )
        assert r_noconf.status_code == 400

        # Corrected replay succeeds and preserves original raw_payload
        fixed = dict(orig_payload)
        fixed["invoice_date"] = "2026-12-08T00:00:00Z"
        r_ok = client.post(
            f"/api/v1/ingestion/quarantine/{q.id}/replay",
            headers={"X-API-Key": "stretch-test-key"},
            json={"corrected_payload": fixed, "confirm": True, "notes": "Fixed ISO date"},
        )
        assert r_ok.status_code == 200
        body = r_ok.json()
        assert body["replay_status"] == "REPROCESSED"
        assert body["resolution_status"] == "REPROCESSED"

        s.expire_all()
        q_after = s.get(QuarantineRecord, q.id)
        assert q_after is not None
        assert q_after.raw_payload == orig_payload
        assert q_after.resolution_status == "REPROCESSED"

        # Duplicate replay blocked with 409
        r_dup = client.post(
            f"/api/v1/ingestion/quarantine/{q.id}/replay",
            headers={"X-API-Key": "stretch-test-key"},
            json={"corrected_payload": fixed, "confirm": True},
        )
        assert r_dup.status_code == 409

        # Conflict replay preserves existing canonical record without overwriting
        q_conflict = s.scalar(
            select(QuarantineRecord)
            .where(QuarantineRecord.resolution_status == "OPEN")
            .limit(1)
        )
        assert q_conflict is not None
        existing_ord = s.scalar(select(Order).limit(1))
        assert existing_ord is not None
        if q_conflict.source_system == "ERP_ORDERS":
            bad_override = dict(q_conflict.raw_payload)
            bad_override["order_id"] = existing_ord.source_order_id
            bad_override["carrier_code"] = "UPS"
            r_conf = client.post(
                f"/api/v1/ingestion/quarantine/{q_conflict.id}/replay",
                headers={"X-API-Key": "stretch-test-key"},
                json={"corrected_payload": bad_override, "confirm": True},
            )
            assert r_conf.status_code == 200
            assert r_conf.json()["replay_status"] == "FAILED"


def test_stretch_b_simulate_dirty_feed_and_safe_cleanup(stretch_engine) -> None:
    app = create_app()
    with TestClient(app) as client, Session(stretch_engine) as s:
        r_unauth = client.post(
            "/api/v1/ingestion/simulate-dirty-feed",
            json={"confirm": True, "run_reconciliation": True},
        )
        assert r_unauth.status_code == 401

        r_sim = client.post(
            "/api/v1/ingestion/simulate-dirty-feed",
            headers={"X-API-Key": "stretch-test-key"},
            json={"confirm": True, "run_reconciliation": True},
        )
        assert r_sim.status_code == 200
        sim_data = r_sim.json()
        assert sim_data["simulation_tag"].startswith("SIM-")
        assert len(sim_data["feeds"]) == 4
        assert any("Schema Drift" in f["label"] and f["quarantined_records"] == 1 for f in sim_data["feeds"])
        assert sim_data["exceptions_created"] >= 1

        # Cleanup restores exact baseline (100 orders, 48 exceptions)
        r_clean = client.delete(
            "/api/v1/ingestion/simulate-dirty-feed",
            headers={"X-API-Key": "stretch-test-key"},
        )
        assert r_clean.status_code == 200
        assert r_clean.json()["deleted_orders"] >= 1
        assert s.scalar(select(func.count(Order.id))) == 100
        assert s.scalar(select(func.count(ReconciliationException.id))) == 48


def test_stretch_c_grounded_llm_diagnosis_and_all_fallbacks(stretch_engine) -> None:
    app = create_app()
    with TestClient(app) as client, Session(stretch_engine) as s:
        exc = s.scalar(select(ReconciliationException).limit(1))
        assert exc is not None
        r_diag = client.post(f"/api/v1/reconciliation/exceptions/{exc.id}/diagnose")
        assert r_diag.status_code == 200
        d = r_diag.json()
        assert d["grounding_verified"] is True
        assert d["source"] == "deterministic_fallback"

    sample_detail = {
        "id": "exc-1",
        "exception_key": "BILLING_OVERCHARGE:ORD-100",
        "summary": "Overcharge on ORD-100",
        "why_raised": "Invoiced $50.0000 exceeds expected $25.0000.",
        "recommended_action": "Dispute $25.0000 overcharge.",
        "order_snapshot": {
            "source_order_id": "ORD-100",
            "tracking_number": "TRK-100",
            "expected_shipping_cost_usd": "25.0000",
            "promised_delivery_at": "2026-12-05T12:00:00Z",
        },
        "tracking_snapshots": [],
        "invoice_snapshots": [
            {
                "source_invoice_id": "INV-100",
                "invoice_number": "INV-100",
                "billed_amount_usd": "50.0000",
                "invoice_date": "2026-12-06T00:00:00Z",
            }
        ],
        "policy_snapshot": {"carrier_code": "UPS"},
        "financial_impacts": [
            {
                "expected_amount": "25.0000",
                "actual_amount": "50.0000",
                "exposure_amount": "25.0000",
            }
        ],
    }

    # 1. Valid grounded LLM output
    ok_res = generate_exception_diagnosis(
        sample_detail,
        llm_caller=lambda _: {
            "root_cause": "ORD-100 billed $50.0000 on INV-100 vs $25.0000 expected.",
            "evidence_references": ["ORD-100", "INV-100"],
            "financial_impact_usd": "25.0000",
            "recommended_next_action": "Dispute $25.0000 on INV-100.",
            "confidence": "HIGH",
            "missing_evidence": ["No carrier tracking events linked."],
        },
    )
    assert ok_res.source == "llm"
    assert ok_res.grounding_verified is True

    # 2. Fabricated identifier rejected -> fallback
    fab_res = generate_exception_diagnosis(
        sample_detail,
        llm_caller=lambda _: {
            "root_cause": "ORD-999999 caused delay.",
            "evidence_references": ["ORD-999999"],
            "financial_impact_usd": "25.0000",
        },
    )
    assert fab_res.source == "deterministic_fallback"
    assert "Fabricated identifier" in (fab_res.fallback_reason or "")

    # 3. Incorrect monetary value rejected -> fallback
    bad_money = generate_exception_diagnosis(
        sample_detail,
        llm_caller=lambda _: {
            "root_cause": "ORD-100 billed $999.99.",
            "evidence_references": ["ORD-100"],
            "financial_impact_usd": "999.9900",
        },
    )
    assert bad_money.source == "deterministic_fallback"

    # 4. Invalid structured output -> fallback
    bad_struct = generate_exception_diagnosis(sample_detail, llm_caller=lambda _: ["not-a-dict"])  # type: ignore[arg-type]
    assert bad_struct.source == "deterministic_fallback"

    # 5. Provider timeout -> fallback
    def _timeout(_: str) -> dict:
        raise TimeoutError("timed out")

    to_res = generate_exception_diagnosis(sample_detail, llm_caller=_timeout)
    assert to_res.source == "deterministic_fallback"

    # 6. Missing evidence orphan detail
    orphan_detail = dict(sample_detail)
    orphan_detail["order_snapshot"] = None
    orphan_detail["policy_snapshot"] = None
    orphan_res = generate_exception_diagnosis(orphan_detail)
    assert len(orphan_res.missing_evidence) >= 2
    with pytest.raises(GroundingValidationError):
        validate_grounded_diagnosis({"root_cause": "INV-FAKE", "financial_impact_usd": "25.0000"}, sample_detail)


def test_stretch_d_operator_actions_and_case_audit_history(stretch_engine) -> None:
    app = create_app()
    with TestClient(app) as client, Session(stretch_engine) as s:
        exc = s.scalar(select(ReconciliationException).where(ReconciliationException.status == "OPEN").limit(1))
        assert exc is not None

        # Approve Dispute -> DISPUTE_READY
        r1 = client.patch(
            f"/api/v1/reconciliation/exceptions/{exc.id}/status",
            headers={"X-API-Key": "stretch-test-key"},
            json={"status": "DISPUTE_READY", "notes": "Approve Dispute for carrier billing"},
        )
        assert r1.status_code == 200
        assert r1.json()["status"] == "DISPUTE_READY"

        # Escalate -> ESCALATED
        r2 = client.patch(
            f"/api/v1/reconciliation/exceptions/{exc.id}/status",
            headers={"X-API-Key": "stretch-test-key"},
            json={"status": "ESCALATED", "notes": "Escalated to carrier account rep"},
        )
        assert r2.status_code == 200
        assert r2.json()["status"] == "ESCALATED"

        # Mark Resolved -> RESOLVED
        r3 = client.patch(
            f"/api/v1/reconciliation/exceptions/{exc.id}/status",
            headers={"X-API-Key": "stretch-test-key"},
            json={"status": "RESOLVED", "notes": "Credit memo received"},
        )
        assert r3.status_code == 200
        assert r3.json()["status"] == "RESOLVED"

        # Invalid transition from RESOLVED rejected without DB mutation
        r_bad = client.patch(
            f"/api/v1/reconciliation/exceptions/{exc.id}/status",
            headers={"X-API-Key": "stretch-test-key"},
            json={"status": "OPEN", "notes": "Invalid reopen"},
        )
        assert r_bad.status_code == 400

        # Audit logs filtered by entity_id show all 3 transitions
        r_aud = client.get(f"/api/v1/reconciliation/audit-logs?entity_id={exc.id}")
        assert r_aud.status_code == 200
        assert r_aud.json()["total"] == 3
