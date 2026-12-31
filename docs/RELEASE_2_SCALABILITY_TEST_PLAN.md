# SWIFTSHIP — Release 2 Scalability & Load Testing Plan

---

## 1. Synthetic Scale Matrix (Isolated PostgreSQL Only)

| Scenario | Orders | Tracking Events | Invoices | Target Ingestion | Target Recon (Cold / Warm) |
|---|---:|---:|---:|---|---|
| **Small** (Current Reference) | `100` | `300` | `100` | `< 100 ms` | `< 50 ms` / `< 25 ms` |
| **Medium** | `1,000` | `3,000` | `1,000` | `< 300 ms` | `< 250 ms` / `< 100 ms` |
| **Large** | `10,000` | `30,000` | `10,000` | `< 2.5 s` | `< 1.5 s` / `< 300 ms` |
| **Stress** | `50,000` | `150,000` | `50,000` | `< 12 s` (chunked) | `< 8 s` / `< 1.5 s` |

---

## 2. Deterministic Correctness & Parity Gate

Every Release 2 optimization must pass a **before/after parity harness**:
1. Run the unoptimized reference engine and the optimized engine on identical synthetic datasets (`100` and `1,000` orders, fixed seed, fixed `reference_time=2026-12-10T00:00:00Z`).
2. Assert exact equality on:
   - Total exception count (`48` on reference dataset).
   - Every `exception_key`, `exception_category`, `exception_code`, and `severity`.
   - Every `FinancialImpact` `impact_key` and `Decimal` `exposure_amount` (`$1,196.8080`, `$511.8080` AP recovery, `$685.0000` SLA penalty).
   - `build_financial_summary()` and `build_control_tower_summary()` JSON payloads.

---

## 3. Concurrency & Contention Tests

- **Concurrent Reconciliation:** Trigger `POST /api/v1/reconciliation/run` from `4` concurrent workers -> verify `pg_advisory_xact_lock` serializes execution cleanly with zero duplicate `UniqueViolation` errors.
- **Concurrent Reads During Ingestion:** Execute `20` concurrent `GET /summary` and `GET /exceptions` calls while ingesting a `5,000`-row batch -> verify zero `500` errors and consistent `Decimal` totals.
