"""Parity, advisory-lock concurrency, and query-count tests for Release 2 Milestone 1."""

import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.diagnostics.control_tower import build_control_tower_summary
from app.models.reconciliation import FinancialImpact, ReconciliationException
from app.reconciliation.engine import (
    RECONCILIATION_ADVISORY_LOCK_KEY,
    run_reconciliation,
)
from app.reconciliation.intelligence import build_financial_summary
from app.reconciliation.lifecycle import transition_exception_status
from app.seed.loader import (
    load_seed_dataset,
    reset_database_tables,
    seed_illustrative_policies,
)

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship_test",
)
REF_TIME = datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc)


@pytest.fixture()
def m1_engine():
    engine = create_engine(TEST_DB_URL)
    yield engine
    engine.dispose()


def test_m1_financial_parity_and_query_count_bound(m1_engine) -> None:
    queries: list[str] = []

    @event.listens_for(m1_engine, "before_cursor_execute")
    def _track(_conn, _cursor, stmt, _params, _ctx, _many):
        queries.append(stmt.split()[0].upper())

    with Session(m1_engine) as s:
        reset_database_tables(s)
        seed_illustrative_policies(s)
        load_seed_dataset(s, Path("../data/seed"))
        s.commit()

        queries.clear()
        run_cold = run_reconciliation(s, reference_time=REF_TIME)
        s.commit()
        cold_q_count = len(queries)

        assert run_cold.exceptions_created == 48
        assert run_cold.total_exposure_usd == Decimal("1196.8080")
        assert cold_q_count <= 25

        queries.clear()
        run_warm = run_reconciliation(s, reference_time=REF_TIME)
        s.commit()
        warm_q_count = len(queries)
        assert run_warm.exceptions_created == 0
        assert run_warm.exceptions_existing == 48
        assert warm_q_count <= 20

        summary = build_financial_summary(s)
        assert summary["total_exceptions"] == 48
        assert summary["total_exposure_usd"] == "1196.8080"
        assert summary["financial_distinction"]["historical_disputed_billing_usd"] == "511.8080"
        assert summary["financial_distinction"]["sla_penalty_exposure_usd"] == "685.0000"
        assert summary["financial_distinction"]["non_financial_operational_risk_count"] == 10

        # Independent Decimal parity check over raw persisted rows
        impacts = s.scalars(select(FinancialImpact)).all()
        exceptions = s.scalars(select(ReconciliationException)).all()
        assert Decimal(summary["total_exposure_usd"]) == sum(
            (i.exposure_amount for i in impacts), Decimal("0.0000")
        )
        assert summary["total_exceptions"] == len(exceptions)

        # Resolve one financial exception and verify Control Tower + rerun parity
        target_imp = impacts[0]
        target_exc = s.get(ReconciliationException, target_imp.exception_id)
        assert target_exc is not None
        transition_exception_status(
            s,
            exc=target_exc,
            new_status="RESOLVED",
            actor="parity_test",
            notes="Verify SQL aggregation after status transition",
        )
        s.commit()

        ct = build_control_tower_summary(s, reference_time=REF_TIME)
        assert Decimal(ct["resolved_exposure_usd"]) == target_imp.exposure_amount
        assert (
            Decimal(ct["resolved_exposure_usd"])
            + Decimal(ct["outstanding_unresolved_exposure_usd"])
        ) == Decimal(ct["cumulative_identified_exposure_usd"])

        run_after = run_reconciliation(s, reference_time=REF_TIME)
        s.commit()
        assert run_after.exceptions_created == 0
        assert run_after.exceptions_existing == 48


def test_concurrent_reconciliation_advisory_lock_and_rollback_recovery(m1_engine) -> None:
    with Session(m1_engine) as s1, Session(m1_engine) as s2:
        # Session 1 holds the transaction-scoped advisory lock
        acquired = s1.execute(
            select(True)
        ).scalar_one()
        assert acquired is True
        from sqlalchemy import text

        got = s1.execute(
            text("SELECT pg_try_advisory_xact_lock(:k)"),
            {"k": RECONCILIATION_ADVISORY_LOCK_KEY},
        ).scalar_one()
        assert got is True

        # Concurrent Session 2 must fail fast with 409 RECONCILIATION_IN_PROGRESS
        with pytest.raises(AppError) as exc_info:
            run_reconciliation(s2, reference_time=REF_TIME)
        assert exc_info.value.status_code == 409
        assert exc_info.value.code == "RECONCILIATION_IN_PROGRESS"
        s2.rollback()

        # Simulate failed first run -> rollback automatically releases advisory lock
        s1.rollback()

        # Subsequent retry in Session 2 succeeds cleanly
        run_retry = run_reconciliation(s2, reference_time=REF_TIME)
        s2.commit()
        assert run_retry.status == "COMPLETED"
