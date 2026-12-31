"""Pydantic schemas for SWIFTSHIP Phase 2 ingestion endpoints."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SourceSystemType = Literal["ERP_ORDERS", "CARRIER_TRACKING", "CARRIER_BILLING"]


class IngestionBatchSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    batch_key: str
    source_system: str
    file_name: str
    file_sha256: str
    file_format: str
    file_size_bytes: int
    blob_url: str | None = None
    status: str
    total_records: int
    processed_records: int
    valid_records: int
    duplicate_records: int
    quarantined_records: int
    failed_records: int
    processing_duration_ms: int | None = None
    error_summary: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime
    completed_at: datetime | None = None


class IngestionUploadResponse(BaseModel):
    is_duplicate_batch: bool
    message: str
    batch: IngestionBatchSummary


class BatchInitiateRequest(BaseModel):
    source_system: SourceSystemType
    file_name: str = Field(min_length=1, max_length=255)
    records: list[dict[str, Any]] = Field(min_length=1, max_length=10000)


class PaginatedBatchesResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[IngestionBatchSummary]


class RawRecordItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    batch_id: uuid.UUID
    source_system: str
    source_record_id: str | None = None
    record_index: int
    payload_hash: str
    ingestion_status: str
    raw_payload: dict[str, Any]
    created_at: datetime


class PaginatedBatchRecordsResponse(BaseModel):
    batch_id: uuid.UUID
    total: int
    limit: int
    offset: int
    items: list[RawRecordItem]


class QuarantineRecordItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    batch_id: uuid.UUID
    raw_record_id: uuid.UUID
    source_system: str
    source_record_id: str | None = None
    validation_stage: str
    failure_code: str
    failure_reason: str
    errors_json: list[dict[str, Any]]
    raw_payload: dict[str, Any]
    resolution_status: str
    resolved_at: datetime | None = None
    created_at: datetime


class PaginatedQuarantineResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[QuarantineRecordItem]


class IngestionHealthResponse(BaseModel):
    status: Literal["ok"]
    supported_sources: list[str]
    supported_formats: list[str]
    supported_currencies: list[str]
    total_batches: int
    total_quarantined_open: int
    timestamp: datetime


class QuarantineReplayRequest(BaseModel):
    corrected_payload: dict[str, Any]
    confirm: bool = False
    notes: str | None = Field(default=None, max_length=500)


class QuarantineReplayResponse(BaseModel):
    quarantine_id: uuid.UUID
    replay_status: Literal["REPROCESSED", "FAILED"]
    resolution_status: str
    replay_batch_id: uuid.UUID
    outcome_status: str
    message: str


class SimulateDirtyFeedRequest(BaseModel):
    confirm: bool = False
    run_reconciliation: bool = True


class SimulationFeedResult(BaseModel):
    label: str
    source_system: str
    status: str
    batch_id: uuid.UUID | None = None
    total_records: int = 0
    valid_records: int = 0
    duplicate_records: int = 0
    quarantined_records: int = 0
    detail: str


class SimulateDirtyFeedResponse(BaseModel):
    simulation_tag: str
    feeds: list[SimulationFeedResult]
    reconciliation_run_id: uuid.UUID | None = None
    exceptions_created: int = 0
    message: str


class SimulationCleanupResponse(BaseModel):
    deleted_batches: int
    deleted_orders: int
    deleted_tracking_events: int
    deleted_invoices: int
    deleted_exceptions: int
    message: str
