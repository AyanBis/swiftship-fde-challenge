"""File intake, format detection, and bounded CSV/JSON parsing."""

import csv
import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import status

from app.core.exceptions import AppError

MAX_UPLOAD_BYTES = 4 * 1024 * 1024  # 4 MB limit (safely below Vercel's 4.5 MB Function limit)
MAX_RECORDS_PER_BATCH = 10_000
ALLOWED_EXTENSIONS = {".csv", ".json"}


@dataclass(frozen=True)
class ParsedSourceFile:
    file_format: str  # "CSV" or "JSON"
    records: list[dict[str, Any]]
    unexpected_columns: list[str]
    missing_required_columns: list[str]


def detect_and_parse_file(
    *,
    filename: str,
    content: bytes,
    source_system: str,
) -> ParsedSourceFile:
    """Validate file size, encoding, extension, content format, and parse rows."""
    if len(content) == 0:
        raise AppError(
            message="Uploaded file is empty.",
            code="EMPTY_FILE",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if len(content) > MAX_UPLOAD_BYTES:
        raise AppError(
            message=f"File exceeds maximum allowed size of {MAX_UPLOAD_BYTES} bytes.",
            code="FILE_TOO_LARGE",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )

    ext = Path(filename or "").suffix.lower()
    if ext and ext not in ALLOWED_EXTENSIONS:
        raise AppError(
            message=f"Unsupported file extension '{ext}'. Allowed: .csv, .json.",
            code="UNSUPPORTED_FILE_EXTENSION",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        text_content = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError(
            message="File must be valid UTF-8 encoded text.",
            code="INVALID_ENCODING",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc

    stripped = text_content.strip()
    if not stripped:
        raise AppError(
            message="Uploaded file contains only whitespace.",
            code="EMPTY_FILE",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    # Detect actual content format regardless of filename extension
    looks_like_json = stripped[0] in ("[", "{")
    if source_system == "CARRIER_TRACKING" and not looks_like_json:
        raise AppError(
            message="CARRIER_TRACKING source requires JSON format.",
            code="UNSUPPORTED_SOURCE_FORMAT",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if looks_like_json:
        records = _parse_json_records(stripped)
        file_format = "JSON"
    else:
        records = _parse_csv_records(stripped)
        file_format = "CSV"

    if not records:
        raise AppError(
            message="No data records found in uploaded file.",
            code="EMPTY_RECORDS",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if len(records) > MAX_RECORDS_PER_BATCH:
        raise AppError(
            message=f"Batch exceeds maximum limit of {MAX_RECORDS_PER_BATCH} records.",
            code="BATCH_TOO_LARGE",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )

    unexpected = _detect_unexpected_columns(records, source_system)
    missing_req = _detect_missing_required_columns(records, source_system)
    return ParsedSourceFile(
        file_format=file_format,
        records=records,
        unexpected_columns=unexpected,
        missing_required_columns=missing_req,
    )


def _parse_json_records(text_content: str) -> list[dict[str, Any]]:
    try:
        parsed = json.loads(text_content)
    except json.JSONDecodeError as exc:
        raise AppError(
            message=f"Malformed JSON payload: {exc.msg} (line {exc.lineno}).",
            code="MALFORMED_JSON",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc

    if isinstance(parsed, list):
        if not all(isinstance(item, dict) for item in parsed):
            raise AppError(
                message="JSON array must contain only JSON objects.",
                code="INVALID_JSON_STRUCTURE",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return parsed

    if isinstance(parsed, dict):
        for wrapper_key in ("records", "orders", "events", "tracking_events", "invoices", "data"):
            if wrapper_key in parsed:
                inner = parsed[wrapper_key]
                if isinstance(inner, list) and all(isinstance(i, dict) for i in inner):
                    return inner
                raise AppError(
                    message=f"JSON wrapper '{wrapper_key}' must be an array of objects.",
                    code="INVALID_JSON_STRUCTURE",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
        return [parsed]

    raise AppError(
        message="JSON root must be an array or object.",
        code="INVALID_JSON_STRUCTURE",
        status_code=status.HTTP_400_BAD_REQUEST,
    )


def _parse_csv_records(text_content: str) -> list[dict[str, Any]]:
    reader = csv.reader(io.StringIO(text_content))
    try:
        header = next(reader)
    except StopIteration as exc:
        raise AppError(
            message="CSV file is missing a header row.",
            code="MALFORMED_CSV",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc

    cleaned_header = [col.strip() for col in header]
    if not cleaned_header or any(col == "" for col in cleaned_header):
        raise AppError(
            message="CSV header contains empty column names.",
            code="MALFORMED_CSV",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    records: list[dict[str, Any]] = []
    for line_num, row in enumerate(reader, start=2):
        if not row or all(cell.strip() == "" for cell in row):
            continue
        if len(row) != len(cleaned_header):
            raise AppError(
                message=f"Malformed CSV at line {line_num}: expected {len(cleaned_header)} columns, got {len(row)}.",
                code="MALFORMED_CSV",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        record = {
            cleaned_header[i]: (row[i].strip() if row[i].strip() != "" else None)
            for i in range(len(cleaned_header))
        }
        records.append(record)
    return records


KNOWN_COLUMNS: dict[str, set[str]] = {
    "ERP_ORDERS": {
        "source_order_id",
        "order_id",
        "tracking_number",
        "carrier_code",
        "carrier",
        "customer_id",
        "customer_tier",
        "service_level",
        "order_status",
        "status",
        "origin_code",
        "destination_code",
        "weight_kg",
        "expected_shipping_cost",
        "order_value",
        "currency",
        "promised_delivery_at",
        "promised_date",
        "shipped_at",
        "delivered_at",
        "source_updated_at",
        "_synthetic_scenario",
    },
    "CARRIER_TRACKING": {
        "source_event_id",
        "event_id",
        "carrier_code",
        "carrier",
        "tracking_number",
        "source_order_id",
        "order_id",
        "event_type",
        "event_timestamp",
        "received_at",
        "location_code",
        "is_late_arrival",
        "is_out_of_order",
    },
    "CARRIER_BILLING": {
        "source_invoice_id",
        "invoice_id",
        "invoice_number",
        "carrier_code",
        "carrier",
        "tracking_number",
        "source_order_id",
        "order_id",
        "billed_amount",
        "invoice_amount",
        "base_charge",
        "fuel_surcharge",
        "accessorial_charge",
        "currency",
        "invoice_date",
        "invoice_timestamp",
        "due_date",
        "billing_status",
    },
}


REQUIRED_COLUMN_GROUPS: dict[str, list[tuple[str, ...]]] = {
    "ERP_ORDERS": [
        ("source_order_id", "order_id"),
        ("carrier_code", "carrier"),
        ("weight_kg",),
        ("expected_shipping_cost", "order_value"),
        ("promised_delivery_at", "promised_date"),
    ],
    "CARRIER_TRACKING": [
        ("source_event_id", "event_id"),
        ("carrier_code", "carrier"),
        ("tracking_number",),
        ("event_type",),
        ("event_timestamp",),
    ],
    "CARRIER_BILLING": [
        ("source_invoice_id", "invoice_id"),
        ("carrier_code", "carrier"),
        ("tracking_number",),
        ("billed_amount", "invoice_amount"),
        ("invoice_date", "invoice_timestamp"),
    ],
}


def _detect_unexpected_columns(
    records: list[dict[str, Any]], source_system: str
) -> list[str]:
    allowed = KNOWN_COLUMNS.get(source_system, set())
    seen_keys: set[str] = set()
    for rec in records:
        seen_keys.update(rec.keys())
    return sorted(seen_keys - allowed)


def _detect_missing_required_columns(
    records: list[dict[str, Any]], source_system: str
) -> list[str]:
    groups = REQUIRED_COLUMN_GROUPS.get(source_system, [])
    seen_keys: set[str] = set()
    for rec in records:
        seen_keys.update(rec.keys())
    missing: list[str] = []
    for group in groups:
        if not any(alias in seen_keys for alias in group):
            missing.append(group[0])
    return sorted(missing)
