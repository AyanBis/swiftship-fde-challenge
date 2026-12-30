# SWIFTSHIP — Business Rules

**Status:** Phase 1 (Illustrative Policy & Integrity Schema Implemented; Reconciliation Engine Pending Phase 2)

This document defines the deterministic business rules enforced at the database layer in Phase 1 (`carrier_policies`, `quarantine_records`, `exceptions`, `financial_impacts`, `audit_logs`) and the reconciliation rules to be executed in Phase 2 inside `backend/app/reconciliation/`, `backend/app/exceptions/`, and `backend/app/finance/`.

---

## 1. Financial Precision & Rounding

1. **Exact Arithmetic**: Every monetary calculation (rate lookup, surcharge sum, invoice variance, net exposure) MUST use Python `decimal.Decimal` and be persisted in PostgreSQL `NUMERIC(14, 4)` (or `NUMERIC(18, 4)` for aggregates).
2. **Currency**: All amounts must carry an explicit ISO-4217 currency code (e.g., `USD`). Cross-currency operations require an explicit FX rate record rather than implicit conversion.
3. **Rounding**: Standardize financial rounding at presentation/settlement boundaries using `ROUND_HALF_UP` to 2 decimal places while preserving 4 decimal places in intermediate ledger lines.

---

## 2. Idempotency & Determinism

1. **Source File Idempotency**: Every ingested file is hashed (SHA-256). Re-uploading an identical file under the same source type must be a deterministic no-op or return the existing batch record.
2. **Reconciliation Determinism**: Running reconciliation twice over the same immutable input dataset and rate card version must produce identical match statuses, exception codes, and financial exposure totals.

---

## 3. Planned Exception Categories (Phase 1+)

- **RATE_VARIANCE**: Carrier billed base rate differs from contracted rate card beyond configured tolerance.
- **DUPLICATE_CHARGE**: Same tracking number / shipment reference billed more than once for the same charge type.
- **UNMATCHED_INVOICE_LINE**: Carrier invoice line has no corresponding WMS/OMS shipment record.
- **MISSING_CARRIER_INVOICE**: Delivered shipment has no carrier invoice within the expected billing window.
- **SURCHARGE_DISCREPANCY**: Accessorial or fuel surcharge does not match contracted rules or shipment attributes (weight/zone).

---

## 4. Auditability

- All state transitions on exceptions and investigations (e.g., `OPEN` -> `IN_REVIEW` -> `DISPUTED` -> `RESOLVED`) must append an immutable audit record capturing actor, timestamp (UTC), previous state, new state, and justification.
