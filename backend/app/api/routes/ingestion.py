"""FastAPI routes for Phase 2 ingestion, batch history, and quarantine inspection."""

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Header, Query, UploadFile, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.security import get_operator_fingerprint, require_mutation_access
from app.database.session import get_db
from app.ingestion.currency import ILLUSTRATIVE_FX_RATES
from app.ingestion.pipeline import ingest_source_bytes
from app.models.ingestion import IngestionBatch, QuarantineRecord, RawRecord
from app.models.logistics import Invoice, Order, TrackingEvent
from app.models.reconciliation import AuditLog, ReconciliationException
from app.reconciliation.engine import run_reconciliation
from app.schemas.ingestion import (
    BatchInitiateRequest,
    IngestionBatchSummary,
    IngestionHealthResponse,
    IngestionUploadResponse,
    PaginatedBatchesResponse,
    PaginatedBatchRecordsResponse,
    PaginatedQuarantineResponse,
    QuarantineRecordItem,
    QuarantineReplayRequest,
    QuarantineReplayResponse,
    RawRecordItem,
    SimulateDirtyFeedRequest,
    SimulateDirtyFeedResponse,
    SimulationCleanupResponse,
    SimulationFeedResult,
    SourceSystemType,
)

router = APIRouter(prefix="/ingestion", tags=["Ingestion"])


@router.post(
    "/upload",
    response_model=IngestionUploadResponse,
    status_code=status.HTTP_200_OK,
    summary="Upload and ingest a CSV or JSON source file",
)
async def upload_source_file(
    source_system: SourceSystemType = Form(...),
    file: UploadFile = File(...),
    _: None = Depends(require_mutation_access),
    db: Session = Depends(get_db),
) -> IngestionUploadResponse:
    """Ingest an ERP order, carrier tracking, or carrier billing file idempotently."""
    content = await file.read()
    outcome = ingest_source_bytes(
        db,
        source_system=source_system,
        filename=file.filename or "upload.json",
        content=content,
    )
    db.commit()
    db.refresh(outcome.batch)

    msg = (
        "Duplicate file upload detected; returning existing completed batch."
        if outcome.is_duplicate_batch
        else f"Batch {outcome.batch.status.lower()}."
    )
    return IngestionUploadResponse(
        is_duplicate_batch=outcome.is_duplicate_batch,
        message=msg,
        batch=IngestionBatchSummary.model_validate(outcome.batch),
    )


@router.post(
    "/batches",
    response_model=IngestionUploadResponse,
    status_code=status.HTTP_200_OK,
    summary="Initiate an ingestion batch from structured JSON records",
)
def initiate_json_batch(
    payload: BatchInitiateRequest,
    _: None = Depends(require_mutation_access),
    db: Session = Depends(get_db),
) -> IngestionUploadResponse:
    """Programmatically submit a JSON record batch for idempotent ingestion."""
    raw_bytes = json.dumps(payload.records, separators=(",", ":"), sort_keys=True).encode(
        "utf-8"
    )
    outcome = ingest_source_bytes(
        db,
        source_system=payload.source_system,
        filename=payload.file_name,
        content=raw_bytes,
    )
    db.commit()
    db.refresh(outcome.batch)

    msg = (
        "Duplicate batch payload detected; returning existing completed batch."
        if outcome.is_duplicate_batch
        else f"Batch {outcome.batch.status.lower()}."
    )
    return IngestionUploadResponse(
        is_duplicate_batch=outcome.is_duplicate_batch,
        message=msg,
        batch=IngestionBatchSummary.model_validate(outcome.batch),
    )


@router.get(
    "/batches",
    response_model=PaginatedBatchesResponse,
    summary="List ingestion batches with pagination and filters",
)
def list_ingestion_batches(
    source_system: SourceSystemType | None = Query(default=None),
    batch_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedBatchesResponse:
    stmt = select(IngestionBatch)
    count_stmt = select(func.count(IngestionBatch.id))

    if source_system:
        stmt = stmt.where(IngestionBatch.source_system == source_system)
        count_stmt = count_stmt.where(IngestionBatch.source_system == source_system)
    if batch_status:
        stmt = stmt.where(IngestionBatch.status == batch_status)
        count_stmt = count_stmt.where(IngestionBatch.status == batch_status)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(IngestionBatch.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return PaginatedBatchesResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[IngestionBatchSummary.model_validate(r) for r in rows],
    )


@router.get(
    "/batches/{batch_id}",
    response_model=IngestionBatchSummary,
    summary="Get detailed ingestion batch status and counts",
)
def get_ingestion_batch(
    batch_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> IngestionBatchSummary:
    batch = db.get(IngestionBatch, batch_id)
    if batch is None:
        raise AppError(
            message=f"Ingestion batch '{batch_id}' not found.",
            code="BATCH_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return IngestionBatchSummary.model_validate(batch)


@router.get(
    "/batches/{batch_id}/records",
    response_model=PaginatedBatchRecordsResponse,
    summary="List paginated raw record lineage for a batch",
)
def get_batch_records(
    batch_id: uuid.UUID,
    ingestion_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedBatchRecordsResponse:
    batch = db.get(IngestionBatch, batch_id)
    if batch is None:
        raise AppError(
            message=f"Ingestion batch '{batch_id}' not found.",
            code="BATCH_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    stmt = select(RawRecord).where(RawRecord.batch_id == batch_id)
    count_stmt = select(func.count(RawRecord.id)).where(RawRecord.batch_id == batch_id)

    if ingestion_status:
        stmt = stmt.where(RawRecord.ingestion_status == ingestion_status)
        count_stmt = count_stmt.where(RawRecord.ingestion_status == ingestion_status)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(RawRecord.record_index.asc()).limit(limit).offset(offset)
    ).all()
    return PaginatedBatchRecordsResponse(
        batch_id=batch_id,
        total=total,
        limit=limit,
        offset=offset,
        items=[RawRecordItem.model_validate(r) for r in rows],
    )


@router.get(
    "/quarantine",
    response_model=PaginatedQuarantineResponse,
    summary="List quarantined records with optional filters",
)
def list_quarantined_records(
    source_system: SourceSystemType | None = Query(default=None),
    failure_code: str | None = Query(default=None),
    resolution_status: str | None = Query(default=None),
    batch_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedQuarantineResponse:
    stmt = select(QuarantineRecord)
    count_stmt = select(func.count(QuarantineRecord.id))

    if source_system:
        stmt = stmt.where(QuarantineRecord.source_system == source_system)
        count_stmt = count_stmt.where(QuarantineRecord.source_system == source_system)
    if failure_code:
        stmt = stmt.where(QuarantineRecord.failure_code == failure_code)
        count_stmt = count_stmt.where(QuarantineRecord.failure_code == failure_code)
    if resolution_status:
        stmt = stmt.where(QuarantineRecord.resolution_status == resolution_status)
        count_stmt = count_stmt.where(QuarantineRecord.resolution_status == resolution_status)
    if batch_id:
        stmt = stmt.where(QuarantineRecord.batch_id == batch_id)
        count_stmt = count_stmt.where(QuarantineRecord.batch_id == batch_id)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(QuarantineRecord.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return PaginatedQuarantineResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[QuarantineRecordItem.model_validate(r) for r in rows],
    )


@router.get(
    "/health",
    response_model=IngestionHealthResponse,
    summary="Ingestion subsystem health and supported capabilities",
)
def ingestion_health(db: Session = Depends(get_db)) -> IngestionHealthResponse:
    total_batches = db.scalar(select(func.count(IngestionBatch.id))) or 0
    total_open_q = (
        db.scalar(
            select(func.count(QuarantineRecord.id)).where(
                QuarantineRecord.resolution_status == "OPEN"
            )
        )
        or 0
    )
    return IngestionHealthResponse(
        status="ok",
        supported_sources=["ERP_ORDERS", "CARRIER_TRACKING", "CARRIER_BILLING"],
        supported_formats=["CSV", "JSON"],
        supported_currencies=sorted(ILLUSTRATIVE_FX_RATES.keys()),
        total_batches=total_batches,
        total_quarantined_open=total_open_q,
        timestamp=datetime.now(timezone.utc),
    )


@router.post(
    "/quarantine/{quarantine_id}/replay",
    response_model=QuarantineReplayResponse,
    summary="Edit a quarantined record and replay it through the ingestion pipeline",
)
def replay_quarantined_record(
    quarantine_id: uuid.UUID,
    payload: QuarantineReplayRequest,
    _: None = Depends(require_mutation_access),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> QuarantineReplayResponse:
    if not payload.confirm:
        raise AppError(
            message="Explicit operator confirmation (confirm=true) is required to replay a quarantined record.",
            code="CONFIRMATION_REQUIRED",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    q = db.get(QuarantineRecord, quarantine_id)
    if q is None:
        raise AppError(
            message=f"Quarantine record '{quarantine_id}' not found.",
            code="QUARANTINE_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if q.resolution_status == "REPROCESSED":
        raise AppError(
            message="Quarantine record has already been reprocessed.",
            code="ALREADY_REPROCESSED",
            status_code=status.HTTP_409_CONFLICT,
        )

    actor = get_operator_fingerprint(x_api_key)
    now = datetime.now(timezone.utc)
    replay_bytes = json.dumps([payload.corrected_payload], separators=(",", ":"), sort_keys=True).encode("utf-8")
    outcome = ingest_source_bytes(
        db,
        source_system=q.source_system,
        filename=f"replay_{str(q.id)[:8]}_{int(now.timestamp())}.json",
        content=replay_bytes,
    )
    raw_row = db.scalar(
        select(RawRecord).where(RawRecord.batch_id == outcome.batch.id).limit(1)
    )
    outcome_status = raw_row.ingestion_status if raw_row is not None else outcome.batch.status

    if outcome_status in ("ACCEPTED", "DUPLICATE"):
        prev_status = q.resolution_status
        q.resolution_status = "REPROCESSED"
        q.resolved_at = now
        db.add(
            AuditLog(
                entity_type="quarantine_record",
                entity_id=str(q.id),
                action="QUARANTINE_REPLAYED",
                actor=actor,
                previous_state={"resolution_status": prev_status, "raw_payload": q.raw_payload},
                new_state={
                    "resolution_status": "REPROCESSED",
                    "replay_batch_id": str(outcome.batch.id),
                    "outcome_status": outcome_status,
                    "corrected_payload": payload.corrected_payload,
                },
                metadata_json={"notes": payload.notes} if payload.notes else {},
                occurred_at=now,
            )
        )
        db.commit()
        return QuarantineReplayResponse(
            quarantine_id=q.id,
            replay_status="REPROCESSED",
            resolution_status=q.resolution_status,
            replay_batch_id=outcome.batch.id,
            outcome_status=outcome_status,
            message=f"Replay succeeded with status '{outcome_status}'. Original raw payload preserved.",
        )

    # Replay failed validation or hit a conflict with an existing canonical record
    new_q = db.scalar(
        select(QuarantineRecord).where(QuarantineRecord.batch_id == outcome.batch.id).limit(1)
    )
    fail_msg = new_q.failure_reason if new_q is not None else f"Replay ended with status '{outcome_status}'."
    db.add(
        AuditLog(
            entity_type="quarantine_record",
            entity_id=str(q.id),
            action="QUARANTINE_REPLAY_FAILED",
            actor=actor,
            previous_state={"resolution_status": q.resolution_status},
            new_state={
                "resolution_status": q.resolution_status,
                "replay_batch_id": str(outcome.batch.id),
                "outcome_status": outcome_status,
            },
            metadata_json={"failure_reason": fail_msg, "notes": payload.notes or ""},
            occurred_at=now,
        )
    )
    db.commit()
    return QuarantineReplayResponse(
        quarantine_id=q.id,
        replay_status="FAILED",
        resolution_status=q.resolution_status,
        replay_batch_id=outcome.batch.id,
        outcome_status=outcome_status,
        message=fail_msg,
    )


@router.post(
    "/simulate-dirty-feed",
    response_model=SimulateDirtyFeedResponse,
    summary="Simulate messy ERP (including renamed column drift), tracking, and billing feeds",
)
def simulate_dirty_feed(
    payload: SimulateDirtyFeedRequest,
    _: None = Depends(require_mutation_access),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> SimulateDirtyFeedResponse:
    if not payload.confirm:
        raise AppError(
            message="Explicit operator confirmation (confirm=true) is required to run simulation.",
            code="CONFIRMATION_REQUIRED",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    actor = get_operator_fingerprint(x_api_key)
    now = datetime.now(timezone.utc)
    sim_tag = f"SIM-{int(now.timestamp())}"
    feeds: list[SimulationFeedResult] = []

    # 1. Valid + duplicate ERP order CSV
    erp_csv = (
        "order_id,customer_id,customer_tier,carrier_code,service_level,origin_code,destination_code,"
        "tracking_number,order_status,weight_kg,expected_shipping_cost,order_date,promised_delivery_at,shipped_at\n"
        f"{sim_tag}-ORD-1,SIM-CUST-1,ENTERPRISE,UPS,EXPRESS,JFK,LAX,{sim_tag}-TRK-1,DELIVERED,4.0,25.00,2026-12-01T10:00:00Z,2026-12-05T12:00:00Z,2026-12-02T10:00:00Z\n"
        f"{sim_tag}-ORD-1,SIM-CUST-1,ENTERPRISE,UPS,EXPRESS,JFK,LAX,{sim_tag}-TRK-1,DELIVERED,4.0,25.00,2026-12-01T10:00:00Z,2026-12-05T12:00:00Z,2026-12-02T10:00:00Z\n"
    ).encode("utf-8")
    b1 = ingest_source_bytes(db, source_system="ERP_ORDERS", filename=f"simulate_dirty_feed_{sim_tag}_erp.csv", content=erp_csv).batch
    feeds.append(
        SimulationFeedResult(
            label="ERP Orders (Valid + Duplicate Row)",
            source_system="ERP_ORDERS",
            status=b1.status,
            batch_id=b1.id,
            total_records=b1.total_records,
            valid_records=b1.valid_records,
            duplicate_records=b1.duplicate_records,
            quarantined_records=b1.quarantined_records,
            detail="Ingested 1 valid order and deduplicated 1 identical repeat row.",
        )
    )

    # 2. Schema-drift ERP CSV with renamed required column (`carrier_name` instead of `carrier_code`)
    drift_csv = (
        "order_id,customer_id,customer_tier,carrier_name,service_level,origin_code,destination_code,"
        "tracking_number,order_status,weight_kg,expected_shipping_cost,order_date,promised_delivery_at,shipped_at\n"
        f"{sim_tag}-ORD-DRIFT,SIM-CUST-2,STANDARD,FEDEX,GROUND,ORD,DFW,{sim_tag}-TRK-DRIFT,DISPATCHED,2.5,18.00,2026-12-01T10:00:00Z,2026-12-06T12:00:00Z,2026-12-02T10:00:00Z\n"
    ).encode("utf-8")
    try:
        b_drift = ingest_source_bytes(db, source_system="ERP_ORDERS", filename=f"simulate_dirty_feed_{sim_tag}_drift.csv", content=drift_csv).batch
        feeds.append(
            SimulationFeedResult(
                label="ERP Schema Drift (Renamed Column)",
                source_system="ERP_ORDERS",
                status=b_drift.status,
                batch_id=b_drift.id,
                total_records=b_drift.total_records,
                valid_records=b_drift.valid_records,
                duplicate_records=b_drift.duplicate_records,
                quarantined_records=b_drift.quarantined_records,
                detail="Processed drift CSV.",
            )
        )
    except AppError as exc:
        feeds.append(
            SimulationFeedResult(
                label="ERP Schema Drift (Renamed Column: carrier_name)",
                source_system="ERP_ORDERS",
                status=f"REJECTED ({exc.code})",
                detail=exc.message,
            )
        )

    # 3. Dirty Carrier Tracking JSON (out-of-order + duplicate webhook + orphan)
    trk_json = json.dumps([
        {"carrier_code": "UPS", "source_event_id": f"{sim_tag}-EVT-2", "tracking_number": f"{sim_tag}-TRK-1", "event_type": "DELIVERED", "event_timestamp": "2026-12-07T14:00:00Z", "received_at": "2026-12-07T14:01:00Z"},
        {"carrier_code": "UPS", "source_event_id": f"{sim_tag}-EVT-1", "tracking_number": f"{sim_tag}-TRK-1", "event_type": "IN_TRANSIT", "event_timestamp": "2026-12-04T09:00:00Z", "received_at": "2026-12-07T14:05:00Z"},
        {"carrier_code": "UPS", "source_event_id": f"{sim_tag}-EVT-2", "tracking_number": f"{sim_tag}-TRK-1", "event_type": "DELIVERED", "event_timestamp": "2026-12-07T14:00:00Z", "received_at": "2026-12-07T14:01:00Z"},
        {"carrier_code": "DHL", "source_event_id": f"{sim_tag}-EVT-ORPH", "tracking_number": f"{sim_tag}-TRK-ORPHAN", "event_type": "PICKED_UP", "event_timestamp": "2026-12-05T10:00:00Z", "received_at": "2026-12-05T10:05:00Z"},
    ]).encode("utf-8")
    b3 = ingest_source_bytes(db, source_system="CARRIER_TRACKING", filename=f"simulate_dirty_feed_{sim_tag}_trk.json", content=trk_json).batch
    feeds.append(
        SimulationFeedResult(
            label="Carrier Tracking (Out-of-Order + Duplicate + Orphan)",
            source_system="CARRIER_TRACKING",
            status=b3.status,
            batch_id=b3.id,
            total_records=b3.total_records,
            valid_records=b3.valid_records,
            duplicate_records=b3.duplicate_records,
            quarantined_records=b3.quarantined_records,
            detail="Accepted out-of-order & orphan events; deduplicated repeat webhook.",
        )
    )

    # 4. Dirty Carrier Billing JSON (overcharge + malformed date + unsupported currency)
    inv_json = json.dumps([
        {"carrier_code": "UPS", "source_invoice_id": f"{sim_tag}-INV-1", "tracking_number": f"{sim_tag}-TRK-1", "source_order_id": f"{sim_tag}-ORD-1", "billed_amount": "65.00", "currency": "USD", "invoice_date": "2026-12-08T00:00:00Z"},
        {"carrier_code": "UPS", "source_invoice_id": f"{sim_tag}-INV-BADDATE", "tracking_number": f"{sim_tag}-TRK-1", "billed_amount": "20.00", "currency": "USD", "invoice_date": "not-a-date"},
        {"carrier_code": "UPS", "source_invoice_id": f"{sim_tag}-INV-BADCCY", "tracking_number": f"{sim_tag}-TRK-1", "billed_amount": "20.00", "currency": "ZZZ", "invoice_date": "2026-12-08T00:00:00Z"},
    ]).encode("utf-8")
    b4 = ingest_source_bytes(db, source_system="CARRIER_BILLING", filename=f"simulate_dirty_feed_{sim_tag}_inv.json", content=inv_json).batch
    feeds.append(
        SimulationFeedResult(
            label="Carrier Billing (Overcharge + Malformed Date + Unsupported Currency)",
            source_system="CARRIER_BILLING",
            status=b4.status,
            batch_id=b4.id,
            total_records=b4.total_records,
            valid_records=b4.valid_records,
            duplicate_records=b4.duplicate_records,
            quarantined_records=b4.quarantined_records,
            detail="Ingested 1 overcharge invoice and quarantined 2 malformed records.",
        )
    )

    recon_run_id = None
    exceptions_created = 0
    if payload.run_reconciliation:
        recon_res = run_reconciliation(db, reference_time=datetime(2026, 12, 10, tzinfo=timezone.utc))
        recon_run_id = recon_res.id
        exceptions_created = recon_res.exceptions_created

    db.add(
        AuditLog(
            entity_type="ingestion_simulation",
            entity_id=sim_tag,
            action="DIRTY_FEED_SIMULATED",
            actor=actor,
            new_state={"simulation_tag": sim_tag, "exceptions_created": exceptions_created},
            metadata_json={"feeds": [f.label for f in feeds]},
            occurred_at=now,
        )
    )
    db.commit()

    return SimulateDirtyFeedResponse(
        simulation_tag=sim_tag,
        feeds=feeds,
        reconciliation_run_id=recon_run_id,
        exceptions_created=exceptions_created,
        message="Dirty-feed simulation executed through production ingestion & reconciliation pipelines.",
    )


@router.delete(
    "/simulate-dirty-feed",
    response_model=SimulationCleanupResponse,
    summary="Clean up SIM- prefixed simulation records without touching baseline data",
)
def cleanup_simulation_records(
    _: None = Depends(require_mutation_access),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> SimulationCleanupResponse:
    actor = get_operator_fingerprint(x_api_key)
    del_exc = db.execute(
        delete(ReconciliationException).where(
            ReconciliationException.exception_key.like("%SIM-%")
        )
    ).rowcount or 0
    del_inv = db.execute(
        delete(Invoice).where(Invoice.source_invoice_id.like("SIM-%"))
    ).rowcount or 0
    del_trk = db.execute(
        delete(TrackingEvent).where(TrackingEvent.source_event_id.like("SIM-%"))
    ).rowcount or 0
    del_ord = db.execute(
        delete(Order).where(Order.source_order_id.like("SIM-%"))
    ).rowcount or 0
    del_batches = db.execute(
        delete(IngestionBatch).where(
            or_(
                IngestionBatch.file_name.like("simulate_dirty_feed_%"),
                IngestionBatch.file_name.like("replay_%"),
            )
        )
    ).rowcount or 0

    db.add(
        AuditLog(
            entity_type="ingestion_simulation",
            entity_id="cleanup",
            action="SIMULATION_CLEANUP",
            actor=actor,
            new_state={
                "deleted_batches": del_batches,
                "deleted_orders": del_ord,
                "deleted_tracking_events": del_trk,
                "deleted_invoices": del_inv,
                "deleted_exceptions": del_exc,
            },
            occurred_at=datetime.now(timezone.utc),
        )
    )
    db.commit()
    return SimulationCleanupResponse(
        deleted_batches=del_batches,
        deleted_orders=del_ord,
        deleted_tracking_events=del_trk,
        deleted_invoices=del_inv,
        deleted_exceptions=del_exc,
        message="Simulation records cleaned up without modifying baseline data.",
    )
