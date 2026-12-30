"""Idempotent, transactional database seed loader for SWIFTSHIP Phase 1."""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.ingestion import IngestionBatch, QuarantineRecord, RawRecord
from app.models.logistics import Invoice, Order, TrackingEvent
from app.models.policy import CarrierPolicy
from app.models.reconciliation import AuditLog
from app.seed.policies import ILLUSTRATIVE_DEMO_POLICIES


@dataclass
class BatchLoadSummary:
    source_system: str
    batch_key: str
    skipped_existing: bool = False
    total_records: int = 0
    valid_records: int = 0
    duplicate_records: int = 0
    quarantined_records: int = 0


@dataclass
class SeedExecutionSummary:
    policies_inserted: int = 0
    batches: list[BatchLoadSummary] = field(default_factory=list)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _payload_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _parse_iso_utc(value: Any, *, required: bool = True) -> datetime | None:
    if value is None or value == "":
        if required:
            raise ValueError("Missing required timestamp.")
        return None
    if not isinstance(value, str):
        raise ValueError("Timestamp must be a date/time string.")

    text_val = value.strip()
    # 1. ISO-8601 (including Z suffix)
    try:
        dt = datetime.fromisoformat(text_val.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass

    # 2. Additional mixed date formats (US MM/DD/YYYY, YYYY/MM/DD, RFC 2822)
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y",
        "%Y/%m/%d %H:%M:%S",
    ):
        try:
            dt = datetime.strptime(text_val, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    from email.utils import parsedate_to_datetime

    try:
        dt = parsedate_to_datetime(text_val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Malformed date/timestamp: {value!r}") from exc


def _parse_decimal(value: Any, *, non_negative: bool = True) -> Decimal:
    if value is None or value == "":
        raise ValueError("Missing numeric amount.")
    raw_str = str(value).strip()
    # Support formatted currency strings such as "$42.50" or "USD 42.50"
    if raw_str.startswith("$"):
        raw_str = raw_str[1:].strip()
    elif raw_str.upper().startswith("USD "):
        raw_str = raw_str[4:].strip()
    raw_str = raw_str.replace(",", "")
    try:
        dec = Decimal(raw_str)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal value: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite decimal value: {value!r}")
    if non_negative and dec < Decimal("0"):
        raise ValueError(f"Amount must be non-negative: {dec}")
    return dec


def _normalize_currency(value: Any) -> str:
    if not value or not isinstance(value, str) or not value.strip():
        return "USD"
    code = value.strip().upper()
    if len(code) != 3 or not code.isalpha():
        raise ValueError(f"Invalid currency code: {value!r}")
    return code


def _classify_validation_error(message: str) -> str:
    lower = message.lower()
    if "missing" in lower or "identifier" in lower or "required" in lower:
        return "MISSING_IDENTIFIER"
    if "timestamp" in lower or "isoformat" in lower or "date" in lower:
        return "MALFORMED_DATE"
    if "decimal" in lower or "amount" in lower or "non-negative" in lower or "weight" in lower:
        return "INVALID_AMOUNT"
    return "SCHEMA_VALIDATION_ERROR"


def reset_database_tables(session: Session) -> None:
    """Truncate all Phase 1 tables in dependency order. Caller must enforce safety checks."""
    session.execute(
        text(
            "TRUNCATE TABLE audit_logs, financial_impacts, exceptions, reconciliation_runs, "
            "quarantine_records, tracking_events, invoices, orders, "
            "raw_records, ingestion_batches, carrier_policies, fx_rates RESTART IDENTITY CASCADE"
        )
    )


def seed_illustrative_policies(session: Session) -> int:
    """Insert illustrative demo policies idempotently."""
    inserted = 0
    for policy_data in ILLUSTRATIVE_DEMO_POLICIES:
        existing = session.scalar(
            select(CarrierPolicy).where(
                CarrierPolicy.carrier_code == policy_data["carrier_code"],
                CarrierPolicy.customer_tier == policy_data["customer_tier"],
                CarrierPolicy.service_level == policy_data["service_level"],
                CarrierPolicy.effective_from == policy_data["effective_from"],
            )
        )
        if existing is None:
            session.add(CarrierPolicy(**policy_data))
            inserted += 1
    session.flush()
    return inserted


def _record_quarantine(
    session: Session,
    *,
    batch: IngestionBatch,
    raw_record: RawRecord,
    source_system: str,
    source_record_id: str | None,
    failure_code: str,
    failure_reason: str,
    raw_payload: dict[str, Any],
) -> None:
    session.add(
        QuarantineRecord(
            batch_id=batch.id,
            raw_record_id=raw_record.id,
            source_system=source_system,
            source_record_id=source_record_id,
            failure_code=failure_code,
            failure_reason=failure_reason,
            raw_payload=raw_payload,
            resolution_status="OPEN",
        )
    )


def _load_orders_file(session: Session, file_path: Path) -> BatchLoadSummary:
    raw_bytes = file_path.read_bytes()
    file_sha = _sha256_bytes(raw_bytes)
    batch_key = f"ERP_ORDERS:{file_sha}"

    existing_batch = session.scalar(
        select(IngestionBatch).where(IngestionBatch.batch_key == batch_key)
    )
    if existing_batch is not None:
        return BatchLoadSummary(
            source_system="ERP_ORDERS",
            batch_key=batch_key,
            skipped_existing=True,
            total_records=existing_batch.total_records,
            valid_records=existing_batch.valid_records,
            duplicate_records=existing_batch.duplicate_records,
            quarantined_records=existing_batch.quarantined_records,
        )

    rows: list[dict[str, Any]] = json.loads(raw_bytes.decode("utf-8"))
    now = datetime.now(timezone.utc)
    batch = IngestionBatch(
        batch_key=batch_key,
        source_system="ERP_ORDERS",
        file_name=file_path.name,
        file_sha256=file_sha,
        status="PENDING",
        total_records=len(rows),
        started_at=now,
        metadata_json={"seed_file": str(file_path.name)},
    )
    session.add(batch)
    session.flush()

    summary = BatchLoadSummary(
        source_system="ERP_ORDERS",
        batch_key=batch_key,
        total_records=len(rows),
    )

    for idx, payload in enumerate(rows, start=1):
        src_id = payload.get("source_order_id") or None
        p_hash = _payload_hash(payload)
        raw_rec = RawRecord(
            batch_id=batch.id,
            source_system="ERP_ORDERS",
            source_record_id=str(src_id) if src_id else None,
            record_index=idx,
            payload_hash=p_hash,
            raw_payload=payload,
            ingestion_status="ACCEPTED",
        )
        session.add(raw_rec)
        session.flush()

        try:
            if not src_id or not isinstance(src_id, str) or not src_id.strip():
                raise ValueError("Missing required identifier: source_order_id")
            carrier_code = payload.get("carrier_code")
            if not carrier_code or not isinstance(carrier_code, str) or not carrier_code.strip():
                raise ValueError("Missing required identifier: carrier_code")
            currency = _normalize_currency(payload.get("currency", "USD"))

            promised_at = _parse_iso_utc(payload.get("promised_delivery_at"), required=True)
            shipped_at = _parse_iso_utc(payload.get("shipped_at"), required=False)
            delivered_at = _parse_iso_utc(payload.get("delivered_at"), required=False)
            source_updated_at = _parse_iso_utc(payload.get("source_updated_at"), required=True)
            weight_kg = _parse_decimal(payload.get("weight_kg"), non_negative=True)
            if weight_kg <= Decimal("0"):
                raise ValueError("weight_kg must be positive.")
            expected_cost = _parse_decimal(
                payload.get("expected_shipping_cost"), non_negative=True
            )
        except ValueError as exc:
            raw_rec.ingestion_status = "QUARANTINED"
            _record_quarantine(
                session,
                batch=batch,
                raw_record=raw_rec,
                source_system="ERP_ORDERS",
                source_record_id=src_id,
                failure_code=_classify_validation_error(str(exc)),
                failure_reason=str(exc),
                raw_payload=payload,
            )
            summary.quarantined_records += 1
            continue

        existing_order = session.scalar(
            select(Order).where(Order.source_order_id == src_id)
        )
        if existing_order is not None:
            existing_raw = session.get(RawRecord, existing_order.raw_record_id)
            if existing_raw is not None and existing_raw.payload_hash == p_hash:
                raw_rec.ingestion_status = "DUPLICATE"
                summary.duplicate_records += 1
            else:
                raw_rec.ingestion_status = "CONFLICT"
                _record_quarantine(
                    session,
                    batch=batch,
                    raw_record=raw_rec,
                    source_system="ERP_ORDERS",
                    source_record_id=src_id,
                    failure_code="CONFLICTING_RECORD",
                    failure_reason=(
                        f"Conflicting ERP order payload for source_order_id={src_id}."
                    ),
                    raw_payload=payload,
                )
                summary.quarantined_records += 1
            continue

        assert promised_at is not None and source_updated_at is not None
        session.add(
            Order(
                raw_record_id=raw_rec.id,
                source_order_id=src_id,
                tracking_number=payload.get("tracking_number"),
                carrier_code=payload["carrier_code"],
                customer_id=payload["customer_id"],
                customer_tier=payload["customer_tier"],
                service_level=payload["service_level"],
                order_status=payload["order_status"],
                origin_code=payload["origin_code"],
                destination_code=payload["destination_code"],
                weight_kg=weight_kg,
                expected_shipping_cost=expected_cost,
                currency=currency,
                promised_delivery_at=promised_at,
                shipped_at=shipped_at,
                delivered_at=delivered_at,
                source_updated_at=source_updated_at,
            )
        )
        summary.valid_records += 1

    batch.valid_records = summary.valid_records
    batch.duplicate_records = summary.duplicate_records
    batch.quarantined_records = summary.quarantined_records
    batch.status = (
        "COMPLETED_WITH_ERRORS" if summary.quarantined_records > 0 else "COMPLETED"
    )
    batch.completed_at = datetime.now(timezone.utc)
    session.flush()
    return summary


def _load_tracking_file(session: Session, file_path: Path) -> BatchLoadSummary:
    raw_bytes = file_path.read_bytes()
    file_sha = _sha256_bytes(raw_bytes)
    batch_key = f"CARRIER_TRACKING:{file_sha}"

    existing_batch = session.scalar(
        select(IngestionBatch).where(IngestionBatch.batch_key == batch_key)
    )
    if existing_batch is not None:
        return BatchLoadSummary(
            source_system="CARRIER_TRACKING",
            batch_key=batch_key,
            skipped_existing=True,
            total_records=existing_batch.total_records,
            valid_records=existing_batch.valid_records,
            duplicate_records=existing_batch.duplicate_records,
            quarantined_records=existing_batch.quarantined_records,
        )

    rows: list[dict[str, Any]] = json.loads(raw_bytes.decode("utf-8"))
    now = datetime.now(timezone.utc)
    batch = IngestionBatch(
        batch_key=batch_key,
        source_system="CARRIER_TRACKING",
        file_name=file_path.name,
        file_sha256=file_sha,
        status="PENDING",
        total_records=len(rows),
        started_at=now,
        metadata_json={"seed_file": str(file_path.name)},
    )
    session.add(batch)
    session.flush()

    summary = BatchLoadSummary(
        source_system="CARRIER_TRACKING",
        batch_key=batch_key,
        total_records=len(rows),
    )

    for idx, payload in enumerate(rows, start=1):
        src_event_id = payload.get("source_event_id") or None
        carrier_code = payload.get("carrier_code") or None
        tracking_number = payload.get("tracking_number") or None
        p_hash = _payload_hash(payload)

        raw_rec = RawRecord(
            batch_id=batch.id,
            source_system="CARRIER_TRACKING",
            source_record_id=str(src_event_id) if src_event_id else None,
            record_index=idx,
            payload_hash=p_hash,
            raw_payload=payload,
            ingestion_status="ACCEPTED",
        )
        session.add(raw_rec)
        session.flush()

        try:
            if not src_event_id or not isinstance(src_event_id, str) or not src_event_id.strip():
                raise ValueError("Missing required identifier: source_event_id")
            if not tracking_number or not isinstance(tracking_number, str) or not tracking_number.strip():
                raise ValueError("Missing required identifier: tracking_number")
            if not carrier_code:
                raise ValueError("Missing required identifier: carrier_code")

            event_ts = _parse_iso_utc(payload.get("event_timestamp"), required=True)
            recv_ts = _parse_iso_utc(payload.get("received_at"), required=True)
        except ValueError as exc:
            raw_rec.ingestion_status = "QUARANTINED"
            _record_quarantine(
                session,
                batch=batch,
                raw_record=raw_rec,
                source_system="CARRIER_TRACKING",
                source_record_id=src_event_id,
                failure_code=_classify_validation_error(str(exc)),
                failure_reason=str(exc),
                raw_payload=payload,
            )
            summary.quarantined_records += 1
            continue

        existing_evt = session.scalar(
            select(TrackingEvent).where(
                TrackingEvent.carrier_code == carrier_code,
                TrackingEvent.source_event_id == src_event_id,
            )
        )
        if existing_evt is not None:
            existing_raw = session.get(RawRecord, existing_evt.raw_record_id)
            if existing_raw is not None and existing_raw.payload_hash == p_hash:
                raw_rec.ingestion_status = "DUPLICATE"
                summary.duplicate_records += 1
            else:
                raw_rec.ingestion_status = "CONFLICT"
                _record_quarantine(
                    session,
                    batch=batch,
                    raw_record=raw_rec,
                    source_system="CARRIER_TRACKING",
                    source_record_id=src_event_id,
                    failure_code="CONFLICTING_RECORD",
                    failure_reason=(
                        f"Conflicting tracking payload for {carrier_code}/{src_event_id}."
                    ),
                    raw_payload=payload,
                )
                summary.quarantined_records += 1
            continue

        matched_order = session.scalar(
            select(Order).where(Order.tracking_number == tracking_number)
        )
        assert event_ts is not None and recv_ts is not None
        session.add(
            TrackingEvent(
                raw_record_id=raw_rec.id,
                order_id=matched_order.id if matched_order else None,
                carrier_code=carrier_code,
                source_event_id=src_event_id,
                tracking_number=tracking_number,
                event_type=payload["event_type"],
                event_timestamp=event_ts,
                received_at=recv_ts,
                location_code=payload.get("location_code"),
                is_late_arrival=bool(payload.get("is_late_arrival", False)),
                is_out_of_order=bool(payload.get("is_out_of_order", False)),
                metadata_json={},
            )
        )
        summary.valid_records += 1

    batch.valid_records = summary.valid_records
    batch.duplicate_records = summary.duplicate_records
    batch.quarantined_records = summary.quarantined_records
    batch.status = (
        "COMPLETED_WITH_ERRORS" if summary.quarantined_records > 0 else "COMPLETED"
    )
    batch.completed_at = datetime.now(timezone.utc)
    session.flush()
    return summary


def _load_billing_file(session: Session, file_path: Path) -> BatchLoadSummary:
    raw_bytes = file_path.read_bytes()
    file_sha = _sha256_bytes(raw_bytes)
    batch_key = f"CARRIER_BILLING:{file_sha}"

    existing_batch = session.scalar(
        select(IngestionBatch).where(IngestionBatch.batch_key == batch_key)
    )
    if existing_batch is not None:
        return BatchLoadSummary(
            source_system="CARRIER_BILLING",
            batch_key=batch_key,
            skipped_existing=True,
            total_records=existing_batch.total_records,
            valid_records=existing_batch.valid_records,
            duplicate_records=existing_batch.duplicate_records,
            quarantined_records=existing_batch.quarantined_records,
        )

    rows: list[dict[str, Any]] = json.loads(raw_bytes.decode("utf-8"))
    now = datetime.now(timezone.utc)
    batch = IngestionBatch(
        batch_key=batch_key,
        source_system="CARRIER_BILLING",
        file_name=file_path.name,
        file_sha256=file_sha,
        status="PENDING",
        total_records=len(rows),
        started_at=now,
        metadata_json={"seed_file": str(file_path.name)},
    )
    session.add(batch)
    session.flush()

    summary = BatchLoadSummary(
        source_system="CARRIER_BILLING",
        batch_key=batch_key,
        total_records=len(rows),
    )

    for idx, payload in enumerate(rows, start=1):
        src_inv_id = payload.get("source_invoice_id") or None
        carrier_code = payload.get("carrier_code") or None
        tracking_number = payload.get("tracking_number") or None
        p_hash = _payload_hash(payload)

        raw_rec = RawRecord(
            batch_id=batch.id,
            source_system="CARRIER_BILLING",
            source_record_id=str(src_inv_id) if src_inv_id else None,
            record_index=idx,
            payload_hash=p_hash,
            raw_payload=payload,
            ingestion_status="ACCEPTED",
        )
        session.add(raw_rec)
        session.flush()

        try:
            if not src_inv_id or not isinstance(src_inv_id, str) or not src_inv_id.strip():
                raise ValueError("Missing required identifier: source_invoice_id")
            if not tracking_number or not isinstance(tracking_number, str) or not tracking_number.strip():
                raise ValueError("Missing required identifier: tracking_number")
            if not carrier_code:
                raise ValueError("Missing required identifier: carrier_code")

            invoice_date = _parse_iso_utc(payload.get("invoice_date"), required=True)
            due_date = _parse_iso_utc(payload.get("due_date"), required=False)
            currency = _normalize_currency(payload.get("currency", "USD"))
            billed_amount = _parse_decimal(payload.get("billed_amount"), non_negative=True)
            base_charge = _parse_decimal(payload.get("base_charge"), non_negative=True)
            fuel_surcharge = _parse_decimal(
                payload.get("fuel_surcharge", "0.0000"), non_negative=True
            )
            accessorial_charge = _parse_decimal(
                payload.get("accessorial_charge", "0.0000"), non_negative=True
            )
        except ValueError as exc:
            raw_rec.ingestion_status = "QUARANTINED"
            _record_quarantine(
                session,
                batch=batch,
                raw_record=raw_rec,
                source_system="CARRIER_BILLING",
                source_record_id=src_inv_id,
                failure_code=_classify_validation_error(str(exc)),
                failure_reason=str(exc),
                raw_payload=payload,
            )
            summary.quarantined_records += 1
            continue

        existing_inv = session.scalar(
            select(Invoice).where(
                Invoice.carrier_code == carrier_code,
                Invoice.source_invoice_id == src_inv_id,
            )
        )
        if existing_inv is not None:
            existing_raw = session.get(RawRecord, existing_inv.raw_record_id)
            if existing_raw is not None and existing_raw.payload_hash == p_hash:
                raw_rec.ingestion_status = "DUPLICATE"
                summary.duplicate_records += 1
            else:
                raw_rec.ingestion_status = "CONFLICT"
                _record_quarantine(
                    session,
                    batch=batch,
                    raw_record=raw_rec,
                    source_system="CARRIER_BILLING",
                    source_record_id=src_inv_id,
                    failure_code="CONFLICTING_RECORD",
                    failure_reason=(
                        f"Conflicting billing payload for {carrier_code}/{src_inv_id}."
                    ),
                    raw_payload=payload,
                )
                summary.quarantined_records += 1
            continue

        matched_order = session.scalar(
            select(Order).where(Order.tracking_number == tracking_number)
        )
        if matched_order is None and payload.get("source_order_id"):
            matched_order = session.scalar(
                select(Order).where(Order.source_order_id == payload["source_order_id"])
            )

        assert invoice_date is not None
        session.add(
            Invoice(
                raw_record_id=raw_rec.id,
                order_id=matched_order.id if matched_order else None,
                carrier_code=carrier_code,
                source_invoice_id=src_inv_id,
                invoice_number=payload["invoice_number"],
                tracking_number=tracking_number,
                source_order_id=payload.get("source_order_id"),
                billed_amount=billed_amount,
                base_charge=base_charge,
                fuel_surcharge=fuel_surcharge,
                accessorial_charge=accessorial_charge,
                currency=currency,
                invoice_date=invoice_date,
                due_date=due_date,
                billing_status="PENDING",
            )
        )
        summary.valid_records += 1

    batch.valid_records = summary.valid_records
    batch.duplicate_records = summary.duplicate_records
    batch.quarantined_records = summary.quarantined_records
    batch.status = (
        "COMPLETED_WITH_ERRORS" if summary.quarantined_records > 0 else "COMPLETED"
    )
    batch.completed_at = datetime.now(timezone.utc)
    session.flush()
    return summary


def load_seed_dataset(session: Session, seed_dir: Path) -> SeedExecutionSummary:
    """Idempotently load policies and all three synthetic source files in one transaction."""
    summary = SeedExecutionSummary()
    summary.policies_inserted = seed_illustrative_policies(session)

    orders_summary = _load_orders_file(session, seed_dir / "erp_orders.json")
    tracking_summary = _load_tracking_file(session, seed_dir / "carrier_tracking.json")
    billing_summary = _load_billing_file(session, seed_dir / "carrier_billing.json")
    summary.batches = [orders_summary, tracking_summary, billing_summary]

    if not all(b.skipped_existing for b in summary.batches):
        session.add(
            AuditLog(
                entity_type="seed_run",
                entity_id=orders_summary.batch_key,
                action="SEED_DATASET_LOADED",
                actor="seed_loader",
                new_state={
                    "policies_inserted": summary.policies_inserted,
                    "batches": [b.__dict__ for b in summary.batches],
                },
                metadata_json={"seed_dir": str(seed_dir)},
                occurred_at=datetime.now(timezone.utc),
            )
        )
    session.flush()
    return summary
