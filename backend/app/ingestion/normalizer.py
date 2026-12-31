"""Source-specific Pydantic schemas, date parsing, and multi-error normalization."""

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ingestion.currency import (
    CurrencyNormalizationError,
    NormalizedMoney,
    normalize_to_usd,
)

EVENT_TYPE_ALIASES: dict[str, str] = {
    "PICKEDUP": "PICKED_UP",
    "PICKED_UP": "PICKED_UP",
    "INTRANSIT": "IN_TRANSIT",
    "IN_TRANSIT": "IN_TRANSIT",
    "OUTFORDELIVERY": "OUT_FOR_DELIVERY",
    "OUT_FOR_DELIVERY": "OUT_FOR_DELIVERY",
    "DELIVERED": "DELIVERED",
    "DELAYED": "DELAYED",
    "LABELCREATED": "LABEL_CREATED",
    "LABEL_CREATED": "LABEL_CREATED",
    "EXCEPTION": "EXCEPTION",
}

ORDER_STATUS_SET = {"CREATED", "DISPATCHED", "DELIVERED", "CANCELLED"}
CUSTOMER_TIER_SET = {"ENTERPRISE", "STANDARD"}
BILLING_STATUS_SET = {"PENDING", "MATCHED", "DISPUTED", "APPROVED", "VOID"}


class RecordValidationError(Exception):
    """Collects one or more field-level validation errors for quarantine."""

    def __init__(self, errors: list[dict[str, str]], validation_stage: str) -> None:
        self.errors = errors
        self.validation_stage = validation_stage
        self.primary_code = errors[0]["code"] if errors else "SCHEMA_VALIDATION_ERROR"
        summary = "; ".join(f"{e['field']}: {e['message']}" for e in errors)
        super().__init__(summary)


def parse_utc_datetime(value: Any, *, required: bool = True) -> datetime | None:
    """Parse ISO-8601, US MM/DD/YYYY, YYYY/MM/DD, or RFC 2822 into UTC datetime."""
    if value is None or (isinstance(value, str) and value.strip() == ""):
        if required:
            raise ValueError("Missing required timestamp.")
        return None
    if not isinstance(value, str):
        raise ValueError("Timestamp must be a date/time string.")

    text_val = value.strip()
    try:
        dt = datetime.fromisoformat(text_val.replace("Z", "+00:00"))
        return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(
            timezone.utc
        )
    except ValueError:
        pass

    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y",
        "%Y/%m/%d %H:%M:%S",
    ):
        try:
            return datetime.strptime(text_val, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    try:
        dt = parsedate_to_datetime(text_val)
        return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(
            timezone.utc
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Malformed date/timestamp: {value!r}") from exc


def _pick(payload: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in payload and payload[key] is not None and str(payload[key]).strip() != "":
            return payload[key]
    return None


def _add_err(
    errors: list[dict[str, str]], field: str, code: str, message: str, stage: str
) -> None:
    errors.append(
        {"field": field, "code": code, "message": message, "stage": stage}
    )


class NormalizedOrderRecord(BaseModel):
    source_order_id: str
    tracking_number: str | None = None
    carrier_code: str
    customer_id: str
    customer_tier: str
    service_level: str
    order_status: str
    origin_code: str
    destination_code: str
    weight_kg: Decimal
    expected_shipping_cost_usd: Decimal
    original_currency: str
    original_expected_cost: Decimal
    fx_rate_used: Decimal
    fx_effective_date: datetime
    fx_source: str
    promised_delivery_at: datetime
    shipped_at: datetime | None = None
    delivered_at: datetime | None = None
    source_updated_at: datetime


class NormalizedTrackingRecord(BaseModel):
    source_event_id: str
    carrier_code: str
    tracking_number: str
    event_type: str
    event_timestamp: datetime
    received_at: datetime
    location_code: str | None = None
    is_late_arrival: bool = False
    is_out_of_order: bool = False


class NormalizedBillingRecord(BaseModel):
    source_invoice_id: str
    invoice_number: str
    carrier_code: str
    tracking_number: str
    source_order_id: str | None = None
    billed_amount_usd: Decimal
    base_charge_usd: Decimal
    fuel_surcharge_usd: Decimal = Field(default=Decimal("0.0000"))
    accessorial_charge_usd: Decimal = Field(default=Decimal("0.0000"))
    original_currency: str
    original_billed_amount: Decimal
    fx_rate_used: Decimal
    fx_effective_date: datetime
    fx_source: str
    invoice_date: datetime
    due_date: datetime | None = None
    billing_status: str = "PENDING"


def normalize_erp_order(
    session: Session,
    payload: dict[str, Any],
    *,
    fx_cache: dict[str, Any] | None = None,
) -> NormalizedOrderRecord:
    errors: list[dict[str, str]] = []

    source_order_id = _pick(payload, "source_order_id", "order_id")
    if not source_order_id:
        _add_err(errors, "source_order_id", "MISSING_IDENTIFIER", "Missing source_order_id.", "SCHEMA_VALIDATION")

    carrier_code = _pick(payload, "carrier_code", "carrier")
    if not carrier_code:
        _add_err(errors, "carrier_code", "MISSING_IDENTIFIER", "Missing carrier_code.", "SCHEMA_VALIDATION")

    customer_id = _pick(payload, "customer_id") or "UNKNOWN"
    tier_raw = str(_pick(payload, "customer_tier") or "STANDARD").strip().upper()
    if tier_raw not in CUSTOMER_TIER_SET:
        _add_err(errors, "customer_tier", "INVALID_ENUM", f"Unsupported customer_tier '{tier_raw}'.", "BUSINESS_VALIDATION")

    status_raw = str(_pick(payload, "order_status", "status") or "CREATED").strip().upper()
    if status_raw not in ORDER_STATUS_SET:
        _add_err(errors, "order_status", "INVALID_ENUM", f"Unsupported order_status '{status_raw}'.", "BUSINESS_VALIDATION")

    weight_val = _pick(payload, "weight_kg")
    weight_kg = Decimal("0")
    if weight_val is None:
        _add_err(errors, "weight_kg", "MISSING_IDENTIFIER", "Missing weight_kg.", "SCHEMA_VALIDATION")
    else:
        try:
            weight_kg = Decimal(str(weight_val).strip())
            if weight_kg <= Decimal("0"):
                _add_err(errors, "weight_kg", "INVALID_AMOUNT", "weight_kg must be positive.", "BUSINESS_VALIDATION")
        except (InvalidOperation, ValueError):
            _add_err(errors, "weight_kg", "INVALID_AMOUNT", f"Invalid weight_kg: {weight_val!r}", "TYPE_CONVERSION")

    money: NormalizedMoney | None = None
    cost_raw = _pick(payload, "expected_shipping_cost", "order_value")
    try:
        money = normalize_to_usd(
            session,
            raw_value=cost_raw,
            raw_currency=payload.get("currency"),
            non_negative=True,
            fx_cache=fx_cache,
        )
    except CurrencyNormalizationError as exc:
        _add_err(errors, "expected_shipping_cost", exc.code, exc.message, "CURRENCY_NORMALIZATION")

    promised_at = shipped_at = delivered_at = source_updated_at = None
    try:
        promised_at = parse_utc_datetime(_pick(payload, "promised_delivery_at", "promised_date"), required=True)
    except ValueError as exc:
        _add_err(errors, "promised_delivery_at", "MALFORMED_DATE", str(exc), "TYPE_CONVERSION")

    try:
        shipped_at = parse_utc_datetime(payload.get("shipped_at"), required=False)
    except ValueError as exc:
        _add_err(errors, "shipped_at", "MALFORMED_DATE", str(exc), "TYPE_CONVERSION")

    try:
        delivered_at = parse_utc_datetime(payload.get("delivered_at"), required=False)
    except ValueError as exc:
        _add_err(errors, "delivered_at", "MALFORMED_DATE", str(exc), "TYPE_CONVERSION")

    try:
        upd_raw = _pick(payload, "source_updated_at")
        source_updated_at = (
            parse_utc_datetime(upd_raw, required=True)
            if upd_raw is not None
            else (delivered_at or shipped_at or promised_at)
        )
    except ValueError as exc:
        _add_err(errors, "source_updated_at", "MALFORMED_DATE", str(exc), "TYPE_CONVERSION")

    if errors or money is None or promised_at is None or source_updated_at is None:
        raise RecordValidationError(errors, errors[0]["stage"] if errors else "SCHEMA_VALIDATION")

    return NormalizedOrderRecord(
        source_order_id=str(source_order_id).strip(),
        tracking_number=str(payload["tracking_number"]).strip() if payload.get("tracking_number") else None,
        carrier_code=str(carrier_code).strip().upper(),
        customer_id=str(customer_id).strip(),
        customer_tier=tier_raw,
        service_level=str(_pick(payload, "service_level") or "GROUND").strip().upper(),
        order_status=status_raw,
        origin_code=str(_pick(payload, "origin_code") or "UNK").strip().upper(),
        destination_code=str(_pick(payload, "destination_code") or "UNK").strip().upper(),
        weight_kg=weight_kg,
        expected_shipping_cost_usd=money.usd_amount,
        original_currency=money.original_currency,
        original_expected_cost=money.original_amount,
        fx_rate_used=money.fx_rate_used,
        fx_effective_date=money.fx_effective_date,
        fx_source=money.fx_source,
        promised_delivery_at=promised_at,
        shipped_at=shipped_at,
        delivered_at=delivered_at,
        source_updated_at=source_updated_at,
    )


def normalize_tracking_event(payload: dict[str, Any]) -> NormalizedTrackingRecord:
    errors: list[dict[str, str]] = []

    source_event_id = _pick(payload, "source_event_id", "event_id")
    if not source_event_id:
        _add_err(errors, "source_event_id", "MISSING_IDENTIFIER", "Missing source_event_id.", "SCHEMA_VALIDATION")

    carrier_code = _pick(payload, "carrier_code", "carrier")
    if not carrier_code:
        _add_err(errors, "carrier_code", "MISSING_IDENTIFIER", "Missing carrier_code.", "SCHEMA_VALIDATION")

    tracking_number = _pick(payload, "tracking_number")
    if not tracking_number:
        _add_err(errors, "tracking_number", "MISSING_IDENTIFIER", "Missing tracking_number.", "SCHEMA_VALIDATION")

    raw_type = str(_pick(payload, "event_type") or "").strip()
    canonical_type = EVENT_TYPE_ALIASES.get(raw_type.replace(" ", "").upper())
    if not canonical_type:
        _add_err(errors, "event_type", "INVALID_ENUM", f"Unsupported event_type '{raw_type}'.", "BUSINESS_VALIDATION")

    event_ts = recv_ts = None
    try:
        event_ts = parse_utc_datetime(_pick(payload, "event_timestamp"), required=True)
    except ValueError as exc:
        _add_err(errors, "event_timestamp", "MALFORMED_DATE", str(exc), "TYPE_CONVERSION")

    try:
        recv_raw = _pick(payload, "received_at")
        recv_ts = parse_utc_datetime(recv_raw, required=True) if recv_raw is not None else event_ts
    except ValueError as exc:
        _add_err(errors, "received_at", "MALFORMED_DATE", str(exc), "TYPE_CONVERSION")

    if errors or event_ts is None or recv_ts is None or canonical_type is None:
        raise RecordValidationError(errors, errors[0]["stage"] if errors else "SCHEMA_VALIDATION")

    return NormalizedTrackingRecord(
        source_event_id=str(source_event_id).strip(),
        carrier_code=str(carrier_code).strip().upper(),
        tracking_number=str(tracking_number).strip(),
        event_type=canonical_type,
        event_timestamp=event_ts,
        received_at=recv_ts,
        location_code=str(payload["location_code"]).strip().upper() if payload.get("location_code") else None,
        is_late_arrival=bool(payload.get("is_late_arrival", False)),
        is_out_of_order=bool(payload.get("is_out_of_order", False)),
    )


def normalize_billing_record(
    session: Session,
    payload: dict[str, Any],
    *,
    fx_cache: dict[str, Any] | None = None,
) -> NormalizedBillingRecord:
    errors: list[dict[str, str]] = []

    source_invoice_id = _pick(payload, "source_invoice_id", "invoice_id")
    if not source_invoice_id:
        _add_err(errors, "source_invoice_id", "MISSING_IDENTIFIER", "Missing source_invoice_id.", "SCHEMA_VALIDATION")

    carrier_code = _pick(payload, "carrier_code", "carrier")
    if not carrier_code:
        _add_err(errors, "carrier_code", "MISSING_IDENTIFIER", "Missing carrier_code.", "SCHEMA_VALIDATION")

    tracking_number = _pick(payload, "tracking_number")
    if not tracking_number:
        _add_err(errors, "tracking_number", "MISSING_IDENTIFIER", "Missing tracking_number.", "SCHEMA_VALIDATION")

    invoice_number = _pick(payload, "invoice_number") or (str(source_invoice_id) if source_invoice_id else None)

    billed_money: NormalizedMoney | None = None
    try:
        billed_money = normalize_to_usd(
            session,
            raw_value=_pick(payload, "billed_amount", "invoice_amount"),
            raw_currency=payload.get("currency"),
            non_negative=True,
            fx_cache=fx_cache,
        )
    except CurrencyNormalizationError as exc:
        _add_err(errors, "billed_amount", exc.code, exc.message, "CURRENCY_NORMALIZATION")

    base_usd = fuel_usd = accessorial_usd = Decimal("0.0000")
    if billed_money is not None:
        rate = billed_money.fx_rate_used
        ccy = billed_money.original_currency
        try:
            base_raw = _pick(payload, "base_charge")
            if base_raw is not None:
                base_usd = normalize_to_usd(session, raw_value=base_raw, raw_currency=ccy, fx_cache=fx_cache).usd_amount
            else:
                base_usd = billed_money.usd_amount
            fuel_raw = _pick(payload, "fuel_surcharge")
            if fuel_raw is not None:
                fuel_usd = normalize_to_usd(session, raw_value=fuel_raw, raw_currency=ccy, fx_cache=fx_cache).usd_amount
            acc_raw = _pick(payload, "accessorial_charge")
            if acc_raw is not None:
                accessorial_usd = normalize_to_usd(session, raw_value=acc_raw, raw_currency=ccy, fx_cache=fx_cache).usd_amount
        except CurrencyNormalizationError as exc:
            _add_err(errors, "charge_breakdown", exc.code, exc.message, "CURRENCY_NORMALIZATION")

    invoice_date = due_date = None
    try:
        invoice_date = parse_utc_datetime(_pick(payload, "invoice_date", "invoice_timestamp"), required=True)
    except ValueError as exc:
        _add_err(errors, "invoice_date", "MALFORMED_DATE", str(exc), "TYPE_CONVERSION")

    try:
        due_date = parse_utc_datetime(payload.get("due_date"), required=False)
    except ValueError as exc:
        _add_err(errors, "due_date", "MALFORMED_DATE", str(exc), "TYPE_CONVERSION")

    billing_status = str(_pick(payload, "billing_status") or "PENDING").strip().upper()
    if billing_status not in BILLING_STATUS_SET:
        _add_err(errors, "billing_status", "INVALID_ENUM", f"Unsupported billing_status '{billing_status}'.", "BUSINESS_VALIDATION")

    if errors or billed_money is None or invoice_date is None or not invoice_number:
        raise RecordValidationError(errors, errors[0]["stage"] if errors else "SCHEMA_VALIDATION")

    return NormalizedBillingRecord(
        source_invoice_id=str(source_invoice_id).strip(),
        invoice_number=str(invoice_number).strip(),
        carrier_code=str(carrier_code).strip().upper(),
        tracking_number=str(tracking_number).strip(),
        source_order_id=str(_pick(payload, "source_order_id", "order_id")).strip()
        if _pick(payload, "source_order_id", "order_id")
        else None,
        billed_amount_usd=billed_money.usd_amount,
        base_charge_usd=base_usd,
        fuel_surcharge_usd=fuel_usd,
        accessorial_charge_usd=accessorial_usd,
        original_currency=billed_money.original_currency,
        original_billed_amount=billed_money.original_amount,
        fx_rate_used=billed_money.fx_rate_used,
        fx_effective_date=billed_money.fx_effective_date,
        fx_source=billed_money.fx_source,
        invoice_date=invoice_date,
        due_date=due_date,
        billing_status=billing_status,
    )
