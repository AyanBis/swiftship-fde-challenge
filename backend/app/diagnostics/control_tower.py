"""Logistics Operations Control Tower and Data Contract Drift diagnostics."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.ingestion import IngestionBatch, QuarantineRecord, RawRecord
from app.models.reconciliation import FinancialImpact, ReconciliationException

FEED_STALE_THRESHOLD = timedelta(hours=24)
SOURCE_SYSTEMS = ("ERP_ORDERS", "CARRIER_TRACKING", "CARRIER_BILLING")


def build_control_tower_summary(
    session: Session,
    *,
    reference_time: datetime | None = None,
) -> dict[str, Any]:
    """Compute operational feed health, quarantine rate, and critical exposure."""
    ref_time = (
        reference_time.astimezone(timezone.utc)
        if reference_time is not None
        else datetime.now(timezone.utc)
    )

    feeds: list[dict[str, Any]] = []
    stale_feeds: list[str] = []

    for source in SOURCE_SYSTEMS:
        latest = session.scalar(
            select(IngestionBatch)
            .where(
                IngestionBatch.source_system == source,
                IngestionBatch.status.in_(("COMPLETED", "COMPLETED_WITH_ERRORS")),
            )
            .order_by(IngestionBatch.completed_at.desc())
            .limit(1)
        )
        if latest is None or latest.completed_at is None:
            feeds.append(
                {
                    "source_system": source,
                    "status": "NO_SUCCESSFUL_RUN",
                    "last_ingested_at": None,
                    "hours_since_last": None,
                    "is_stale": True,
                }
            )
            stale_feeds.append(source)
        else:
            age = ref_time - latest.completed_at
            hours = round(age.total_seconds() / 3600, 2)
            is_stale = age > FEED_STALE_THRESHOLD
            if is_stale:
                stale_feeds.append(source)
            feeds.append(
                {
                    "source_system": source,
                    "status": latest.status,
                    "last_ingested_at": latest.completed_at.isoformat(),
                    "hours_since_last": hours,
                    "is_stale": is_stale,
                }
            )

    # Count directly from raw_records and quarantine_records (unique constraints prevent
    # double-counting across interrupted-batch retries or duplicate batch submissions).
    total_rows = session.scalar(select(func.count(RawRecord.id))) or 0
    total_quarantined = session.scalar(select(func.count(QuarantineRecord.id))) or 0
    quarantine_rate_pct = (
        str(
            (
                Decimal(total_quarantined) * Decimal("100") / Decimal(total_rows)
            ).quantize(Decimal("0.01"))
        )
        if total_rows > 0
        else "0.00"
    )

    open_critical_high = (
        session.scalar(
            select(func.count(ReconciliationException.id)).where(
                ReconciliationException.status != "RESOLVED",
                ReconciliationException.severity.in_(("CRITICAL", "HIGH")),
            )
        )
        or 0
    )

    exp_row = session.execute(
        select(
            func.coalesce(func.sum(FinancialImpact.exposure_amount), Decimal("0.0000")),
            func.coalesce(
                func.sum(
                    case(
                        (
                            ReconciliationException.status != "RESOLVED",
                            FinancialImpact.exposure_amount,
                        ),
                        else_=Decimal("0.0000"),
                    )
                ),
                Decimal("0.0000"),
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            ReconciliationException.status == "RESOLVED",
                            FinancialImpact.exposure_amount,
                        ),
                        else_=Decimal("0.0000"),
                    )
                ),
                Decimal("0.0000"),
            ),
        )
        .select_from(FinancialImpact)
        .join(
            ReconciliationException,
            ReconciliationException.id == FinancialImpact.exception_id,
        )
    ).one()
    cumulative_exposure = Decimal(exp_row[0])
    outstanding_exposure = Decimal(exp_row[1])
    resolved_exposure = Decimal(exp_row[2])

    return {
        "reference_time": ref_time.isoformat(),
        "feeds": feeds,
        "stale_feeds": stale_feeds,
        "total_source_rows": int(total_rows),
        "total_quarantined_rows": int(total_quarantined),
        "quarantine_rate_pct": quarantine_rate_pct,
        "open_critical_high_exceptions": int(open_critical_high),
        "cumulative_identified_exposure_usd": str(
            cumulative_exposure.quantize(Decimal("0.0001"))
        ),
        "outstanding_unresolved_exposure_usd": str(
            outstanding_exposure.quantize(Decimal("0.0001"))
        ),
        "resolved_exposure_usd": str(resolved_exposure.quantize(Decimal("0.0001"))),
        "current_exposure_usd": str(outstanding_exposure.quantize(Decimal("0.0001"))),
    }


def detect_data_contract_drift(session: Session) -> dict[str, Any]:
    """Detect schema drift (unexpected/renamed columns) and validation drift."""
    batches = session.scalars(
        select(IngestionBatch).order_by(IngestionBatch.created_at.desc())
    ).all()
    quarantines = session.scalars(select(QuarantineRecord)).all()

    findings: list[dict[str, Any]] = []

    # 1. Unexpected / renamed / missing columns captured during CSV/JSON parsing
    for b in batches:
        meta = b.metadata_json or {}
        unexpected = meta.get("unexpected_columns") or []
        if unexpected:
            findings.append(
                {
                    "drift_type": "UNEXPECTED_OR_RENAMED_COLUMNS",
                    "source_system": b.source_system,
                    "batch_id": str(b.id),
                    "file_name": b.file_name,
                    "columns": unexpected,
                    "plain_english": (
                        f"Source file '{b.file_name}' ({b.source_system}) contained "
                        f"unexpected or renamed column(s): {', '.join(unexpected)}."
                    ),
                }
            )
        missing_req = meta.get("missing_required_columns") or []
        if missing_req:
            findings.append(
                {
                    "drift_type": "MISSING_REQUIRED_COLUMNS",
                    "source_system": b.source_system,
                    "batch_id": str(b.id),
                    "file_name": b.file_name,
                    "columns": missing_req,
                    "plain_english": (
                        f"Source file '{b.file_name}' ({b.source_system}) is missing "
                        f"required column(s): {', '.join(missing_req)}."
                    ),
                }
            )

    # 2. Validation / type / currency / missing-field drift aggregated from quarantine
    grouped: dict[tuple[str, str, str], int] = defaultdict(int)
    for q in quarantines:
        grouped[(q.source_system, q.failure_code, q.validation_stage)] += 1

    for (src, code, stage), cnt in sorted(grouped.items()):
        findings.append(
            {
                "drift_type": f"QUARANTINE_{code}",
                "source_system": src,
                "validation_stage": stage,
                "failure_code": code,
                "affected_records": cnt,
                "plain_english": (
                    f"{cnt} record(s) from {src} failed at {stage} with {code}."
                ),
            }
        )

    return {
        "total_drift_signals": len(findings),
        "findings": findings,
    }
