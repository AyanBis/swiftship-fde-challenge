"""Production-quality ingestion pipeline orchestrating intake, normalization, idempotency, and quarantine."""

import hashlib
import json
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ingestion.currency import ensure_illustrative_fx_rates, load_fx_rate_cache
from app.ingestion.normalizer import (
    RecordValidationError,
    normalize_billing_record,
    normalize_erp_order,
    normalize_tracking_event,
)
from app.ingestion.parser import ParsedSourceFile, detect_and_parse_file
from app.ingestion.storage import get_storage_provider, sanitize_filename
from app.models.ingestion import IngestionBatch, QuarantineRecord, RawRecord
from app.models.logistics import Invoice, Order, TrackingEvent
from app.models.reconciliation import AuditLog


@dataclass
class IngestionOutcome:
    batch: IngestionBatch
    is_duplicate_batch: bool


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _payload_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def ingest_source_bytes(
    session: Session,
    *,
    source_system: str,
    filename: str,
    content: bytes,
) -> IngestionOutcome:
    """Validate, parse, normalize, and persist a source upload idempotently."""
    started_perf = time.perf_counter()
    safe_name = sanitize_filename(filename)
    parsed: ParsedSourceFile = detect_and_parse_file(
        filename=safe_name,
        content=content,
        source_system=source_system,
    )

    file_sha = _sha256_bytes(content)
    batch_key = f"{source_system}:{file_sha}"

    existing_batch = session.scalar(
        select(IngestionBatch).where(IngestionBatch.batch_key == batch_key)
    )
    if existing_batch is not None:
        if existing_batch.status in ("COMPLETED", "COMPLETED_WITH_ERRORS"):
            return IngestionOutcome(batch=existing_batch, is_duplicate_batch=True)
        # Interrupted or failed batch: resume processing remaining rows safely
        return _process_batch_records(
            session,
            batch=existing_batch,
            records=parsed.records,
            started_perf=started_perf,
            is_retry=True,
        )

    settings = get_settings()
    storage = get_storage_provider(
        settings.blob_read_write_token,
        is_vercel=settings.is_vercel,
    )
    artifact = storage.save(batch_key=batch_key, filename=safe_name, content=content)

    now = datetime.now(timezone.utc)
    batch = IngestionBatch(
        batch_key=batch_key,
        source_system=source_system,
        file_name=safe_name,
        file_sha256=file_sha,
        file_format=parsed.file_format,
        file_size_bytes=len(content),
        blob_url=artifact.uri,
        status="PENDING",
        total_records=len(parsed.records),
        processed_records=0,
        valid_records=0,
        duplicate_records=0,
        quarantined_records=0,
        failed_records=0,
        started_at=now,
        metadata_json={
            "storage_provider": artifact.provider,
            "unexpected_columns": parsed.unexpected_columns,
            "missing_required_columns": parsed.missing_required_columns,
        },
    )

    try:
        with session.begin_nested():
            session.add(batch)
            session.flush()
    except IntegrityError:
        # Concurrent duplicate submission race: fetch winning batch
        concurrent_batch = session.scalar(
            select(IngestionBatch).where(IngestionBatch.batch_key == batch_key)
        )
        if concurrent_batch is not None:
            return IngestionOutcome(batch=concurrent_batch, is_duplicate_batch=True)
        raise

    session.add(
        AuditLog(
            entity_type="ingestion_batch",
            entity_id=str(batch.id),
            action="BATCH_STARTED",
            actor="ingestion_api",
            new_state={"batch_key": batch_key, "total_records": len(parsed.records)},
            metadata_json={"source_system": source_system, "file_format": parsed.file_format},
            occurred_at=now,
        )
    )
    session.flush()

    return _process_batch_records(
        session,
        batch=batch,
        records=parsed.records,
        started_perf=started_perf,
        is_retry=False,
    )


_INGESTION_CHUNK_SIZE = 500


def _process_batch_records(
    session: Session,
    *,
    batch: IngestionBatch,
    records: list[dict[str, Any]],
    started_perf: float,
    is_retry: bool,
) -> IngestionOutcome:
    ensure_illustrative_fx_rates(session)
    fx_cache = (
        load_fx_rate_cache(session)
        if batch.source_system in {"ERP_ORDERS", "CARRIER_BILLING"}
        else None
    )

    existing_indices: set[int] = set()
    if is_retry:
        existing_indices = set(
            session.scalars(
                select(RawRecord.record_index).where(RawRecord.batch_id == batch.id)
            ).all()
        )

    pending = [
        (idx, payload)
        for idx, payload in enumerate(records, start=1)
        if idx not in existing_indices
    ]

    for start in range(0, len(pending), _INGESTION_CHUNK_SIZE):
        chunk = pending[start : start + _INGESTION_CHUNK_SIZE]
        try:
            with session.begin_nested():
                _process_chunk_bulk(session, batch=batch, chunk=chunk, fx_cache=fx_cache)
        except IntegrityError:
            _process_chunk_row_by_row(session, batch=batch, chunk=chunk)

    duration_ms = int((time.perf_counter() - started_perf) * 1000)
    batch.processing_duration_ms = duration_ms
    batch.completed_at = datetime.now(timezone.utc)
    if batch.processed_records < batch.total_records:
        batch.status = "FAILED"
    elif batch.quarantined_records > 0:
        batch.status = "COMPLETED_WITH_ERRORS"
    else:
        batch.status = "COMPLETED"

    session.add(
        AuditLog(
            entity_type="ingestion_batch",
            entity_id=str(batch.id),
            action="BATCH_RETRIED_COMPLETED" if is_retry else "BATCH_COMPLETED",
            actor="ingestion_api",
            new_state={
                "status": batch.status,
                "valid_records": batch.valid_records,
                "duplicate_records": batch.duplicate_records,
                "quarantined_records": batch.quarantined_records,
            },
            metadata_json={"processing_duration_ms": duration_ms},
            occurred_at=batch.completed_at,
        )
    )
    session.flush()
    return IngestionOutcome(batch=batch, is_duplicate_batch=False)


def _process_chunk_bulk(
    session: Session,
    *,
    batch: IngestionBatch,
    chunk: list[tuple[int, dict[str, Any]]],
    fx_cache: dict[str, Any] | None = None,
) -> None:
    """Normalize, deduplicate via chunk prefetch, and bulk-insert Raw/Quarantine/Canonical rows."""
    now_ts = datetime.now(timezone.utc)
    normalized: list[tuple[int, dict[str, Any], str | None, str, Any | None, RecordValidationError | None]] = []

    for idx, payload in chunk:
        src_id = _extract_source_id(batch.source_system, payload)
        p_hash = _payload_hash(payload)
        try:
            if batch.source_system == "ERP_ORDERS":
                norm = normalize_erp_order(session, payload, fx_cache=fx_cache)
            elif batch.source_system == "CARRIER_TRACKING":
                norm = normalize_tracking_event(payload)
            else:
                norm = normalize_billing_record(session, payload, fx_cache=fx_cache)
            normalized.append((idx, payload, src_id, p_hash, norm, None))
        except RecordValidationError as exc:
            normalized.append((idx, payload, src_id, p_hash, None, exc))

    # Prefetch existing canonical records for this chunk
    existing_erp: dict[str, uuid.UUID] = {}
    existing_trk: dict[tuple[str, str], uuid.UUID] = {}
    existing_inv: dict[tuple[str, str], uuid.UUID] = {}
    order_by_trk: dict[str, uuid.UUID] = {}
    order_by_src: dict[str, uuid.UUID] = {}

    valid_norms = [item[4] for item in normalized if item[4] is not None]
    if batch.source_system == "ERP_ORDERS" and valid_norms:
        oids = [n.source_order_id for n in valid_norms]
        for s_oid, raw_id in session.execute(
            select(Order.source_order_id, Order.raw_record_id).where(
                Order.source_order_id.in_(oids)
            )
        ).all():
            existing_erp[s_oid] = raw_id
    elif batch.source_system == "CARRIER_TRACKING" and valid_norms:
        keys = [(n.carrier_code, n.source_event_id) for n in valid_norms]
        trks = [n.tracking_number for n in valid_norms if n.tracking_number]
        for c_code, ev_id, raw_id in session.execute(
            select(TrackingEvent.carrier_code, TrackingEvent.source_event_id, TrackingEvent.raw_record_id).where(
                tuple_(TrackingEvent.carrier_code, TrackingEvent.source_event_id).in_(keys)
            )
        ).all():
            existing_trk[(c_code, ev_id)] = raw_id
        if trks:
            for t_num, o_id in session.execute(
                select(Order.tracking_number, Order.id).where(Order.tracking_number.in_(trks))
            ).all():
                if t_num:
                    order_by_trk[t_num] = o_id
    elif batch.source_system == "CARRIER_BILLING" and valid_norms:
        keys = [(n.carrier_code, n.source_invoice_id) for n in valid_norms]
        trks = [n.tracking_number for n in valid_norms if n.tracking_number]
        s_oids = [n.source_order_id for n in valid_norms if n.source_order_id]
        for c_code, inv_id, raw_id in session.execute(
            select(Invoice.carrier_code, Invoice.source_invoice_id, Invoice.raw_record_id).where(
                tuple_(Invoice.carrier_code, Invoice.source_invoice_id).in_(keys)
            )
        ).all():
            existing_inv[(c_code, inv_id)] = raw_id
        if trks:
            for t_num, o_id in session.execute(
                select(Order.tracking_number, Order.id).where(Order.tracking_number.in_(trks))
            ).all():
                if t_num:
                    order_by_trk[t_num] = o_id
        if s_oids:
            for s_oid, o_id in session.execute(
                select(Order.source_order_id, Order.id).where(Order.source_order_id.in_(s_oids))
            ).all():
                order_by_src[s_oid] = o_id

    ref_raw_ids = list(
        set(existing_erp.values()) | set(existing_trk.values()) | set(existing_inv.values())
    )
    raw_hash_by_id: dict[uuid.UUID, str] = {}
    if ref_raw_ids:
        for r_id, r_hash in session.execute(
            select(RawRecord.id, RawRecord.payload_hash).where(RawRecord.id.in_(ref_raw_ids))
        ).all():
            raw_hash_by_id[r_id] = r_hash

    raw_rows: list[dict[str, Any]] = []
    quar_rows: list[dict[str, Any]] = []
    erp_rows: list[dict[str, Any]] = []
    trk_rows: list[dict[str, Any]] = []
    inv_rows: list[dict[str, Any]] = []

    intra_erp: dict[str, str] = {}
    intra_trk: dict[tuple[str, str], str] = {}
    intra_inv: dict[tuple[str, str], str] = {}

    for idx, payload, src_id, p_hash, norm, err in normalized:
        raw_id = uuid.uuid4()
        if err is not None:
            raw_rows.append(
                {
                    "id": raw_id,
                    "batch_id": batch.id,
                    "source_system": batch.source_system,
                    "source_record_id": src_id,
                    "record_index": idx,
                    "payload_hash": p_hash,
                    "raw_payload": payload,
                    "ingestion_status": "QUARANTINED",
                    "created_at": now_ts,
                    "updated_at": now_ts,
                }
            )
            quar_rows.append(
                {
                    "id": uuid.uuid4(),
                    "batch_id": batch.id,
                    "raw_record_id": raw_id,
                    "source_system": batch.source_system,
                    "source_record_id": src_id,
                    "validation_stage": err.validation_stage,
                    "failure_code": err.primary_code,
                    "failure_reason": str(err),
                    "errors_json": err.errors,
                    "raw_payload": payload,
                    "resolution_status": "OPEN",
                    "created_at": now_ts,
                    "updated_at": now_ts,
                }
            )
            batch.processed_records += 1
            batch.quarantined_records += 1
            continue

        existing_hash: str | None = None
        conflict_src_id: str | None = None
        if batch.source_system == "ERP_ORDERS":
            if norm.source_order_id in existing_erp:
                existing_hash = raw_hash_by_id.get(existing_erp[norm.source_order_id])
                conflict_src_id = norm.source_order_id
            elif norm.source_order_id in intra_erp:
                existing_hash = intra_erp[norm.source_order_id]
                conflict_src_id = norm.source_order_id
        elif batch.source_system == "CARRIER_TRACKING":
            k = (norm.carrier_code, norm.source_event_id)
            if k in existing_trk:
                existing_hash = raw_hash_by_id.get(existing_trk[k])
                conflict_src_id = norm.source_event_id
            elif k in intra_trk:
                existing_hash = intra_trk[k]
                conflict_src_id = norm.source_event_id
        else:
            k = (norm.carrier_code, norm.source_invoice_id)
            if k in existing_inv:
                existing_hash = raw_hash_by_id.get(existing_inv[k])
                conflict_src_id = norm.source_invoice_id
            elif k in intra_inv:
                existing_hash = intra_inv[k]
                conflict_src_id = norm.source_invoice_id

        if conflict_src_id is not None:
            if existing_hash == p_hash:
                raw_rows.append(
                    {
                        "id": raw_id,
                        "batch_id": batch.id,
                        "source_system": batch.source_system,
                        "source_record_id": src_id,
                        "record_index": idx,
                        "payload_hash": p_hash,
                        "raw_payload": payload,
                        "ingestion_status": "DUPLICATE",
                        "created_at": now_ts,
                        "updated_at": now_ts,
                    }
                )
                batch.processed_records += 1
                batch.duplicate_records += 1
            else:
                raw_rows.append(
                    {
                        "id": raw_id,
                        "batch_id": batch.id,
                        "source_system": batch.source_system,
                        "source_record_id": src_id,
                        "record_index": idx,
                        "payload_hash": p_hash,
                        "raw_payload": payload,
                        "ingestion_status": "CONFLICT",
                        "created_at": now_ts,
                        "updated_at": now_ts,
                    }
                )
                quar_rows.append(
                    {
                        "id": uuid.uuid4(),
                        "batch_id": batch.id,
                        "raw_record_id": raw_id,
                        "source_system": batch.source_system,
                        "source_record_id": conflict_src_id,
                        "validation_stage": "DUPLICATE_CONFLICT",
                        "failure_code": "CONFLICTING_RECORD",
                        "failure_reason": f"Conflicting payload for existing source record '{conflict_src_id}'.",
                        "errors_json": [
                            {
                                "field": "source_record_id",
                                "code": "CONFLICTING_RECORD",
                                "message": f"Payload differs from previously accepted record '{conflict_src_id}'.",
                                "stage": "DUPLICATE_CONFLICT",
                            }
                        ],
                        "raw_payload": payload,
                        "resolution_status": "OPEN",
                        "created_at": now_ts,
                        "updated_at": now_ts,
                    }
                )
                batch.processed_records += 1
                batch.quarantined_records += 1
            continue

        raw_rows.append(
            {
                "id": raw_id,
                "batch_id": batch.id,
                "source_system": batch.source_system,
                "source_record_id": src_id,
                "record_index": idx,
                "payload_hash": p_hash,
                "raw_payload": payload,
                "ingestion_status": "ACCEPTED",
                "created_at": now_ts,
                "updated_at": now_ts,
            }
        )
        batch.processed_records += 1
        batch.valid_records += 1

        if batch.source_system == "ERP_ORDERS":
            intra_erp[norm.source_order_id] = p_hash
            erp_rows.append(
                {
                    "id": uuid.uuid4(),
                    "raw_record_id": raw_id,
                    "source_order_id": norm.source_order_id,
                    "tracking_number": norm.tracking_number,
                    "carrier_code": norm.carrier_code,
                    "customer_id": norm.customer_id,
                    "customer_tier": norm.customer_tier,
                    "service_level": norm.service_level,
                    "order_status": norm.order_status,
                    "origin_code": norm.origin_code,
                    "destination_code": norm.destination_code,
                    "weight_kg": norm.weight_kg,
                    "expected_shipping_cost": norm.expected_shipping_cost_usd,
                    "currency": "USD",
                    "original_currency": norm.original_currency,
                    "original_expected_cost": norm.original_expected_cost,
                    "fx_rate_used": norm.fx_rate_used,
                    "fx_effective_date": norm.fx_effective_date,
                    "fx_source": norm.fx_source,
                    "promised_delivery_at": norm.promised_delivery_at,
                    "shipped_at": norm.shipped_at,
                    "delivered_at": norm.delivered_at,
                    "source_updated_at": norm.source_updated_at,
                    "created_at": now_ts,
                    "updated_at": now_ts,
                }
            )
        elif batch.source_system == "CARRIER_TRACKING":
            intra_trk[(norm.carrier_code, norm.source_event_id)] = p_hash
            trk_rows.append(
                {
                    "id": uuid.uuid4(),
                    "raw_record_id": raw_id,
                    "order_id": order_by_trk.get(norm.tracking_number) if norm.tracking_number else None,
                    "carrier_code": norm.carrier_code,
                    "source_event_id": norm.source_event_id,
                    "tracking_number": norm.tracking_number,
                    "event_type": norm.event_type,
                    "event_timestamp": norm.event_timestamp,
                    "received_at": norm.received_at,
                    "location_code": norm.location_code,
                    "is_late_arrival": norm.is_late_arrival,
                    "is_out_of_order": norm.is_out_of_order,
                    "metadata_json": {},
                    "created_at": now_ts,
                    "updated_at": now_ts,
                }
            )
        else:
            intra_inv[(norm.carrier_code, norm.source_invoice_id)] = p_hash
            matched_oid = order_by_trk.get(norm.tracking_number) if norm.tracking_number else None
            if matched_oid is None and norm.source_order_id:
                matched_oid = order_by_src.get(norm.source_order_id)
            inv_rows.append(
                {
                    "id": uuid.uuid4(),
                    "raw_record_id": raw_id,
                    "order_id": matched_oid,
                    "carrier_code": norm.carrier_code,
                    "source_invoice_id": norm.source_invoice_id,
                    "invoice_number": norm.invoice_number,
                    "tracking_number": norm.tracking_number,
                    "source_order_id": norm.source_order_id,
                    "billed_amount": norm.billed_amount_usd,
                    "base_charge": norm.base_charge_usd,
                    "fuel_surcharge": norm.fuel_surcharge_usd,
                    "accessorial_charge": norm.accessorial_charge_usd,
                    "currency": "USD",
                    "original_currency": norm.original_currency,
                    "original_billed_amount": norm.original_billed_amount,
                    "fx_rate_used": norm.fx_rate_used,
                    "fx_effective_date": norm.fx_effective_date,
                    "fx_source": norm.fx_source,
                    "invoice_date": norm.invoice_date,
                    "due_date": norm.due_date,
                    "billing_status": norm.billing_status,
                    "created_at": now_ts,
                    "updated_at": now_ts,
                }
            )

    if raw_rows:
        session.execute(pg_insert(RawRecord).values(raw_rows))
    if quar_rows:
        session.execute(pg_insert(QuarantineRecord).values(quar_rows))
    if erp_rows:
        session.execute(pg_insert(Order).values(erp_rows))
    if trk_rows:
        session.execute(pg_insert(TrackingEvent).values(trk_rows))
    if inv_rows:
        session.execute(pg_insert(Invoice).values(inv_rows))


def _process_chunk_row_by_row(
    session: Session,
    *,
    batch: IngestionBatch,
    chunk: list[tuple[int, dict[str, Any]]],
) -> None:
    """Safe row-level SAVEPOINT fallback when a chunk encounters a concurrent IntegrityError."""
    for idx, payload in chunk:
        src_id = _extract_source_id(batch.source_system, payload)
        p_hash = _payload_hash(payload)

        with session.begin_nested():
            raw_rec = RawRecord(
                batch_id=batch.id,
                source_system=batch.source_system,
                source_record_id=src_id,
                record_index=idx,
                payload_hash=p_hash,
                raw_payload=payload,
                ingestion_status="ACCEPTED",
            )
            session.add(raw_rec)
            session.flush()

            try:
                status_outcome = _process_single_record(
                    session,
                    batch=batch,
                    raw_rec=raw_rec,
                    payload=payload,
                    payload_hash=p_hash,
                )
            except RecordValidationError as exc:
                raw_rec.ingestion_status = "QUARANTINED"
                _insert_quarantine(
                    session,
                    batch=batch,
                    raw_rec=raw_rec,
                    source_record_id=src_id,
                    validation_stage=exc.validation_stage,
                    failure_code=exc.primary_code,
                    failure_reason=str(exc),
                    errors_json=exc.errors,
                    payload=payload,
                )
                status_outcome = "QUARANTINED"

            batch.processed_records += 1
            if status_outcome == "ACCEPTED":
                batch.valid_records += 1
            elif status_outcome == "DUPLICATE":
                batch.duplicate_records += 1
            elif status_outcome == "QUARANTINED":
                batch.quarantined_records += 1


def _extract_source_id(source_system: str, payload: dict[str, Any]) -> str | None:
    keys = {
        "ERP_ORDERS": ("source_order_id", "order_id"),
        "CARRIER_TRACKING": ("source_event_id", "event_id"),
        "CARRIER_BILLING": ("source_invoice_id", "invoice_id"),
    }.get(source_system, ())
    for k in keys:
        val = payload.get(k)
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return None


def _insert_quarantine(
    session: Session,
    *,
    batch: IngestionBatch,
    raw_rec: RawRecord,
    source_record_id: str | None,
    validation_stage: str,
    failure_code: str,
    failure_reason: str,
    errors_json: list[dict[str, Any]],
    payload: dict[str, Any],
) -> None:
    session.add(
        QuarantineRecord(
            batch_id=batch.id,
            raw_record_id=raw_rec.id,
            source_system=batch.source_system,
            source_record_id=source_record_id,
            validation_stage=validation_stage,
            failure_code=failure_code,
            failure_reason=failure_reason,
            errors_json=errors_json,
            raw_payload=payload,
            resolution_status="OPEN",
        )
    )


def _process_single_record(
    session: Session,
    *,
    batch: IngestionBatch,
    raw_rec: RawRecord,
    payload: dict[str, Any],
    payload_hash: str,
) -> str:
    if batch.source_system == "ERP_ORDERS":
        norm = normalize_erp_order(session, payload)
        existing = session.scalar(
            select(Order).where(Order.source_order_id == norm.source_order_id)
        )
        if existing is not None:
            return _handle_existing_canonical(
                session,
                batch=batch,
                raw_rec=raw_rec,
                existing_raw_id=existing.raw_record_id,
                payload_hash=payload_hash,
                source_record_id=norm.source_order_id,
                payload=payload,
            )
        session.add(
            Order(
                raw_record_id=raw_rec.id,
                source_order_id=norm.source_order_id,
                tracking_number=norm.tracking_number,
                carrier_code=norm.carrier_code,
                customer_id=norm.customer_id,
                customer_tier=norm.customer_tier,
                service_level=norm.service_level,
                order_status=norm.order_status,
                origin_code=norm.origin_code,
                destination_code=norm.destination_code,
                weight_kg=norm.weight_kg,
                expected_shipping_cost=norm.expected_shipping_cost_usd,
                currency="USD",
                original_currency=norm.original_currency,
                original_expected_cost=norm.original_expected_cost,
                fx_rate_used=norm.fx_rate_used,
                fx_effective_date=norm.fx_effective_date,
                fx_source=norm.fx_source,
                promised_delivery_at=norm.promised_delivery_at,
                shipped_at=norm.shipped_at,
                delivered_at=norm.delivered_at,
                source_updated_at=norm.source_updated_at,
            )
        )
        return "ACCEPTED"

    if batch.source_system == "CARRIER_TRACKING":
        norm_t = normalize_tracking_event(payload)
        existing_t = session.scalar(
            select(TrackingEvent).where(
                TrackingEvent.carrier_code == norm_t.carrier_code,
                TrackingEvent.source_event_id == norm_t.source_event_id,
            )
        )
        if existing_t is not None:
            return _handle_existing_canonical(
                session,
                batch=batch,
                raw_rec=raw_rec,
                existing_raw_id=existing_t.raw_record_id,
                payload_hash=payload_hash,
                source_record_id=norm_t.source_event_id,
                payload=payload,
            )
        matched_order = session.scalar(
            select(Order).where(Order.tracking_number == norm_t.tracking_number)
        )
        session.add(
            TrackingEvent(
                raw_record_id=raw_rec.id,
                order_id=matched_order.id if matched_order else None,
                carrier_code=norm_t.carrier_code,
                source_event_id=norm_t.source_event_id,
                tracking_number=norm_t.tracking_number,
                event_type=norm_t.event_type,
                event_timestamp=norm_t.event_timestamp,
                received_at=norm_t.received_at,
                location_code=norm_t.location_code,
                is_late_arrival=norm_t.is_late_arrival,
                is_out_of_order=norm_t.is_out_of_order,
                metadata_json={},
            )
        )
        return "ACCEPTED"

    # CARRIER_BILLING
    norm_b = normalize_billing_record(session, payload)
    existing_b = session.scalar(
        select(Invoice).where(
            Invoice.carrier_code == norm_b.carrier_code,
            Invoice.source_invoice_id == norm_b.source_invoice_id,
        )
    )
    if existing_b is not None:
        return _handle_existing_canonical(
            session,
            batch=batch,
            raw_rec=raw_rec,
            existing_raw_id=existing_b.raw_record_id,
            payload_hash=payload_hash,
            source_record_id=norm_b.source_invoice_id,
            payload=payload,
        )

    matched_order = session.scalar(
        select(Order).where(Order.tracking_number == norm_b.tracking_number)
    )
    if matched_order is None and norm_b.source_order_id:
        matched_order = session.scalar(
            select(Order).where(Order.source_order_id == norm_b.source_order_id)
        )

    # Note: Logical duplicate invoices (different source_invoice_id for same order)
    # are intentionally inserted as canonical Invoices for Phase 3 reconciliation.
    session.add(
        Invoice(
            raw_record_id=raw_rec.id,
            order_id=matched_order.id if matched_order else None,
            carrier_code=norm_b.carrier_code,
            source_invoice_id=norm_b.source_invoice_id,
            invoice_number=norm_b.invoice_number,
            tracking_number=norm_b.tracking_number,
            source_order_id=norm_b.source_order_id,
            billed_amount=norm_b.billed_amount_usd,
            base_charge=norm_b.base_charge_usd,
            fuel_surcharge=norm_b.fuel_surcharge_usd,
            accessorial_charge=norm_b.accessorial_charge_usd,
            currency="USD",
            original_currency=norm_b.original_currency,
            original_billed_amount=norm_b.original_billed_amount,
            fx_rate_used=norm_b.fx_rate_used,
            fx_effective_date=norm_b.fx_effective_date,
            fx_source=norm_b.fx_source,
            invoice_date=norm_b.invoice_date,
            due_date=norm_b.due_date,
            billing_status=norm_b.billing_status,
        )
    )
    return "ACCEPTED"


def _handle_existing_canonical(
    session: Session,
    *,
    batch: IngestionBatch,
    raw_rec: RawRecord,
    existing_raw_id: uuid.UUID,
    payload_hash: str,
    source_record_id: str,
    payload: dict[str, Any],
) -> str:
    existing_raw = session.get(RawRecord, existing_raw_id)
    if existing_raw is not None and existing_raw.payload_hash == payload_hash:
        raw_rec.ingestion_status = "DUPLICATE"
        return "DUPLICATE"

    raw_rec.ingestion_status = "CONFLICT"
    _insert_quarantine(
        session,
        batch=batch,
        raw_rec=raw_rec,
        source_record_id=source_record_id,
        validation_stage="DUPLICATE_CONFLICT",
        failure_code="CONFLICTING_RECORD",
        failure_reason=f"Conflicting payload for existing source record '{source_record_id}'.",
        errors_json=[
            {
                "field": "source_record_id",
                "code": "CONFLICTING_RECORD",
                "message": f"Payload differs from previously accepted record '{source_record_id}'.",
                "stage": "DUPLICATE_CONFLICT",
            }
        ],
        payload=payload,
    )
    return "QUARANTINED"
