"""FastAPI routes for Phase 2 ingestion, batch history, and quarantine inspection."""

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.security import require_mutation_access
from app.database.session import get_db
from app.ingestion.currency import ILLUSTRATIVE_FX_RATES
from app.ingestion.pipeline import ingest_source_bytes
from app.models.ingestion import IngestionBatch, QuarantineRecord, RawRecord
from app.schemas.ingestion import (
    BatchInitiateRequest,
    IngestionBatchSummary,
    IngestionHealthResponse,
    IngestionUploadResponse,
    PaginatedBatchesResponse,
    PaginatedBatchRecordsResponse,
    PaginatedQuarantineResponse,
    QuarantineRecordItem,
    RawRecordItem,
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
