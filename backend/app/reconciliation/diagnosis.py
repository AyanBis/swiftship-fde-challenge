"""Grounded LLM + deterministic template fallback diagnosis for persisted exceptions."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field


class GroundingValidationError(ValueError):
    """Raised when an LLM diagnosis cites fabricated IDs or mismatched monetary values."""


class ExceptionDiagnosisResponse(BaseModel):
    exception_id: str
    root_cause: str
    evidence_references: list[str] = Field(default_factory=list)
    relevant_timestamps: list[str] = Field(default_factory=list)
    expected_vs_actual_usd: dict[str, str] = Field(default_factory=dict)
    financial_impact_usd: str
    recommended_next_action: str
    confidence: Literal["HIGH", "MEDIUM", "LOW"]
    missing_evidence: list[str] = Field(default_factory=list)
    source: Literal["llm", "deterministic_fallback"]
    grounding_verified: bool
    fallback_reason: str | None = None
    authority_note: str = (
        "Authoritative financial figures are computed in Python/PostgreSQL, not by the LLM."
    )


_ID_TOKEN_RE = re.compile(r"\b(?:ORD|TRK|INV|EVT|SIM-ORD|SIM-TRK|SIM-INV|SIM-EVT)-[A-Za-z0-9_-]+\b")
_DOLLAR_RE = re.compile(r"\$([0-9]+(?:\.[0-9]+)?)")
_ISO_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?\b")


def _collect_allowed_evidence(detail: dict[str, Any]) -> tuple[set[str], set[Decimal], list[str]]:
    """Extract all valid identifiers, Decimal dollar amounts, and timestamps from persisted evidence."""
    ids: set[str] = set()
    if detail.get("exception_key"):
        ids.add(str(detail["exception_key"]))

    amounts: set[Decimal] = {Decimal("0"), Decimal("0.00"), Decimal("0.0000")}
    timestamps: list[str] = []

    def _add_amt(val: Any) -> None:
        if val is None:
            return
        try:
            d = Decimal(str(val))
            amounts.add(d.quantize(Decimal("0.0001")))
            amounts.add(d.quantize(Decimal("0.01")))
        except (InvalidOperation, ValueError):
            pass

    ord_snap = detail.get("order_snapshot")
    if isinstance(ord_snap, dict):
        for k in ("source_order_id", "tracking_number"):
            if ord_snap.get(k):
                ids.add(str(ord_snap[k]))
        _add_amt(ord_snap.get("expected_shipping_cost_usd"))
        _add_amt(ord_snap.get("original_amount"))
        for k in ("promised_delivery_at", "shipped_at", "delivered_at"):
            if ord_snap.get(k):
                timestamps.append(f"{k}: {ord_snap[k]}")

    for evt in detail.get("tracking_snapshots") or []:
        if isinstance(evt, dict):
            for k in ("source_event_id", "tracking_number"):
                if evt.get(k):
                    ids.add(str(evt[k]))
            if evt.get("event_timestamp"):
                timestamps.append(f"tracking({evt.get('event_type')}): {evt['event_timestamp']}")

    for inv in detail.get("invoice_snapshots") or []:
        if isinstance(inv, dict):
            for k in ("source_invoice_id", "invoice_number", "tracking_number"):
                if inv.get(k):
                    ids.add(str(inv[k]))
            _add_amt(inv.get("billed_amount_usd"))
            _add_amt(inv.get("original_amount"))
            if inv.get("invoice_date"):
                timestamps.append(f"invoice({inv.get('invoice_number')}): {inv['invoice_date']}")

    total_exp = Decimal("0.0000")
    for imp in detail.get("financial_impacts") or []:
        if isinstance(imp, dict):
            _add_amt(imp.get("expected_amount"))
            _add_amt(imp.get("actual_amount"))
            _add_amt(imp.get("exposure_amount"))
            try:
                total_exp += Decimal(str(imp.get("exposure_amount") or "0"))
            except (InvalidOperation, ValueError):
                pass
    _add_amt(total_exp)

    return ids, amounts, timestamps


def validate_grounded_diagnosis(
    candidate: dict[str, Any],
    detail: dict[str, Any],
) -> None:
    """Reject fabricated identifiers, unsupported timestamps, or ungrounded monetary figures."""
    allowed_ids, allowed_amounts, allowed_ts_list = _collect_allowed_evidence(detail)
    allowed_ts_blob = " ".join(allowed_ts_list)
    allowed_dates = set(_ISO_DATE_RE.findall(allowed_ts_blob))
    allowed_date_prefixes = {d[:10] for d in allowed_dates}

    text_blobs = [
        str(candidate.get("root_cause") or ""),
        str(candidate.get("recommended_next_action") or ""),
        " ".join(str(x) for x in (candidate.get("evidence_references") or [])),
        " ".join(str(x) for x in (candidate.get("relevant_timestamps") or [])),
    ]
    combined = " ".join(text_blobs)

    for token in _ID_TOKEN_RE.findall(combined):
        if token not in allowed_ids:
            raise GroundingValidationError(f"Fabricated identifier cited: {token}")

    for ts_token in _ISO_DATE_RE.findall(combined):
        if ts_token not in allowed_ts_blob and ts_token[:10] not in allowed_date_prefixes:
            raise GroundingValidationError(f"Unsupported timestamp cited: {ts_token}")

    for raw_num in _DOLLAR_RE.findall(combined):
        try:
            d4 = Decimal(raw_num).quantize(Decimal("0.0001"))
            d2 = Decimal(raw_num).quantize(Decimal("0.01"))
        except InvalidOperation as exc:
            raise GroundingValidationError(f"Malformed dollar figure: ${raw_num}") from exc
        if d4 not in allowed_amounts and d2 not in allowed_amounts:
            raise GroundingValidationError(f"Ungrounded dollar amount cited: ${raw_num}")

    # Authoritative financial impact must match backend calculation
    impacts = detail.get("financial_impacts") or []
    expected_total = sum(
        (Decimal(str(i.get("exposure_amount") or "0")) for i in impacts),
        Decimal("0.0000"),
    ).quantize(Decimal("0.0001"))
    claimed = candidate.get("financial_impact_usd")
    if claimed is not None:
        try:
            if Decimal(str(claimed)).quantize(Decimal("0.0001")) != expected_total:
                raise GroundingValidationError(
                    f"Claimed financial_impact_usd {claimed} != authoritative {expected_total}"
                )
        except InvalidOperation as exc:
            raise GroundingValidationError("Invalid financial_impact_usd") from exc


def build_deterministic_diagnosis(
    detail: dict[str, Any],
    *,
    fallback_reason: str | None = None,
) -> ExceptionDiagnosisResponse:
    """Build a 100%-grounded deterministic template diagnosis from persisted evidence."""
    allowed_ids, _, timestamps = _collect_allowed_evidence(detail)
    impacts = detail.get("financial_impacts") or []
    total_exp = sum(
        (Decimal(str(i.get("exposure_amount") or "0")) for i in impacts),
        Decimal("0.0000"),
    ).quantize(Decimal("0.0001"))
    total_expected = sum(
        (Decimal(str(i.get("expected_amount") or "0")) for i in impacts),
        Decimal("0.0000"),
    ).quantize(Decimal("0.0001"))
    total_actual = sum(
        (Decimal(str(i.get("actual_amount") or "0")) for i in impacts),
        Decimal("0.0000"),
    ).quantize(Decimal("0.0001"))

    missing: list[str] = []
    if not detail.get("order_snapshot"):
        missing.append("No matching ERP order found (orphan record).")
    if not detail.get("tracking_snapshots"):
        missing.append("No carrier tracking events linked.")
    if not detail.get("invoice_snapshots"):
        missing.append("No carrier invoice linked.")
    if not detail.get("policy_snapshot"):
        missing.append("No carrier policy matched.")

    confidence: Literal["HIGH", "MEDIUM", "LOW"] = (
        "HIGH" if len(missing) == 0 else ("MEDIUM" if len(missing) <= 2 else "LOW")
    )

    return ExceptionDiagnosisResponse(
        exception_id=str(detail["id"]),
        root_cause=str(detail.get("why_raised") or detail.get("summary") or "Deterministic exception detected."),
        evidence_references=sorted(allowed_ids),
        relevant_timestamps=timestamps,
        expected_vs_actual_usd={
            "expected_usd": f"{total_expected:.4f}",
            "actual_usd": f"{total_actual:.4f}",
        },
        financial_impact_usd=f"{total_exp:.4f}",
        recommended_next_action=str(
            detail.get("recommended_action")
            or "Review linked ERP, tracking, and invoice records and transition status."
        ),
        confidence=confidence,
        missing_evidence=missing,
        source="deterministic_fallback",
        grounding_verified=True,
        fallback_reason=fallback_reason,
    )


def _default_openai_caller(prompt: str, timeout_s: float = 8.0) -> dict[str, Any]:
    """Optional server-side OpenAI JSON-mode call; raises if unconfigured or unreachable."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY not configured")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    req_body = json.dumps(
        {
            "model": model,
            "response_format": {"type": "json_object"},
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a logistics reconciliation analyst. Return JSON with keys: "
                        "root_cause, evidence_references, relevant_timestamps, expected_vs_actual_usd, "
                        "financial_impact_usd, recommended_next_action, confidence, missing_evidence. "
                        "Cite ONLY identifiers, timestamps, and dollar amounts present in the provided JSON."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        data=req_body,
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = data["choices"][0]["message"]["content"]
    return json.loads(content)


def generate_exception_diagnosis(
    detail: dict[str, Any],
    *,
    llm_caller: Callable[[str], dict[str, Any]] | None = None,
) -> ExceptionDiagnosisResponse:
    """Generate a grounded diagnosis using optional LLM with deterministic template fallback."""
    caller = llm_caller or _default_openai_caller
    prompt = json.dumps(detail, default=str)

    try:
        raw_out = caller(prompt)
        if not isinstance(raw_out, dict):
            raise ValueError("LLM output must be a JSON object")
        validate_grounded_diagnosis(raw_out, detail)
        base = build_deterministic_diagnosis(detail)
        return ExceptionDiagnosisResponse(
            exception_id=base.exception_id,
            root_cause=str(raw_out.get("root_cause") or base.root_cause),
            evidence_references=[
                str(x) for x in (raw_out.get("evidence_references") or base.evidence_references)
            ],
            relevant_timestamps=[
                str(x) for x in (raw_out.get("relevant_timestamps") or base.relevant_timestamps)
            ],
            expected_vs_actual_usd=base.expected_vs_actual_usd,
            financial_impact_usd=base.financial_impact_usd,
            recommended_next_action=str(
                raw_out.get("recommended_next_action") or base.recommended_next_action
            ),
            confidence=(
                raw_out["confidence"]
                if raw_out.get("confidence") in ("HIGH", "MEDIUM", "LOW")
                else base.confidence
            ),
            missing_evidence=[
                str(x) for x in (raw_out.get("missing_evidence") or base.missing_evidence)
            ],
            source="llm",
            grounding_verified=True,
            fallback_reason=None,
        )
    except Exception as exc:
        return build_deterministic_diagnosis(detail, fallback_reason=str(exc))
