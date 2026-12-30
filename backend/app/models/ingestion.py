"""Ingestion batch, raw source record, and quarantine models."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class IngestionBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tracks each idempotent source-file ingestion run."""

    __tablename__ = "ingestion_batches"
    __table_args__ = (
        CheckConstraint(
            "source_system IN ('ERP_ORDERS', 'CARRIER_TRACKING', 'CARRIER_BILLING')",
            name="valid_source_system",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'COMPLETED', 'COMPLETED_WITH_ERRORS', 'FAILED')",
            name="valid_batch_status",
        ),
        Index("ix_ingestion_batches_source_system", "source_system"),
        Index("ix_ingestion_batches_file_sha256", "file_sha256"),
        Index("ix_ingestion_batches_status", "status"),
    )

    batch_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    source_system: Mapped[str] = mapped_column(String(64), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False, default="JSON")
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    blob_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")

    total_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quarantined_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processing_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    raw_records: Mapped[list["RawRecord"]] = relationship(
        back_populates="batch",
        cascade="all, delete-orphan",
    )
    quarantine_records: Mapped[list["QuarantineRecord"]] = relationship(
        back_populates="batch",
        cascade="all, delete-orphan",
    )


class RawRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Immutable verbatim source record preserving full lineage to ingestion_batches."""

    __tablename__ = "raw_records"
    __table_args__ = (
        UniqueConstraint("batch_id", "record_index", name="uq_raw_records_batch_index"),
        CheckConstraint(
            "ingestion_status IN ('ACCEPTED', 'DUPLICATE', 'QUARANTINED', 'CONFLICT')",
            name="valid_ingestion_status",
        ),
        Index("ix_raw_records_batch_id", "batch_id"),
        Index("ix_raw_records_source_record_id", "source_record_id"),
        Index("ix_raw_records_payload_hash", "payload_hash"),
        Index("ix_raw_records_ingestion_status", "ingestion_status"),
    )

    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingestion_batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_system: Mapped[str] = mapped_column(String(64), nullable=False)
    source_record_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    record_index: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    ingestion_status: Mapped[str] = mapped_column(String(32), nullable=False)

    batch: Mapped[IngestionBatch] = relationship(back_populates="raw_records")
    quarantine_record: Mapped["QuarantineRecord | None"] = relationship(
        back_populates="raw_record",
        uselist=False,
    )


class QuarantineRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Preserves invalid, malformed, or conflicting source records for triage."""

    __tablename__ = "quarantine_records"
    __table_args__ = (
        CheckConstraint(
            "resolution_status IN ('OPEN', 'REPROCESSED', 'DISMISSED')",
            name="valid_resolution_status",
        ),
        Index("ix_quarantine_records_batch_id", "batch_id"),
        Index("ix_quarantine_records_failure_code", "failure_code"),
        Index("ix_quarantine_records_resolution_status", "resolution_status"),
    )

    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingestion_batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    raw_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("raw_records.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    source_system: Mapped[str] = mapped_column(String(64), nullable=False)
    source_record_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    validation_stage: Mapped[str] = mapped_column(
        String(64), nullable=False, default="SCHEMA_VALIDATION"
    )
    failure_code: Mapped[str] = mapped_column(String(64), nullable=False)
    failure_reason: Mapped[str] = mapped_column(Text, nullable=False)
    errors_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    resolution_status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN")
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    batch: Mapped[IngestionBatch] = relationship(back_populates="quarantine_records")
    raw_record: Mapped[RawRecord] = relationship(back_populates="quarantine_record")
