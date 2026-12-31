# SWIFTSHIP — Release 2 Reconciliation Optimization Design

**Module:** `backend/app/reconciliation/engine.py`, `backend/app/reconciliation/intelligence.py`

---

## 1. Architecture Before vs. After

- **Before:** `run_reconciliation()` looped over every `DetectedException`, issuing 1 `SELECT` on `exceptions`, 1 `SAVEPOINT`, 1 `INSERT`, 1 `flush()`, and 1 `SELECT` on `financial_impacts` (`56,019` SQL queries at `10,000` orders). `build_financial_summary()` loaded all `exceptions` and `financial_impacts` into Python memory.
- **After:**
  1. `_acquire_reconciliation_lock()` executes `SELECT pg_try_advisory_xact_lock(7381920456123)` inside the reconciliation transaction; concurrent callers receive `409 RECONCILIATION_INPROGRESS` immediately without blocking serverless workers.
  2. Existing `exception_key` and `impact_key` sets are prefetched in 2 queries.
  3. New exceptions and impacts are bulk-inserted in `2,500`-row chunks via `pg_insert(...).on_conflict_do_nothing(...).returning(...)`, preserving all PK/FK relationships and idempotency without per-row `SAVEPOINT`s.
  4. `build_financial_summary()` and `rank_top_three_fixes_sql()` compute all breakdowns and top-3 actions directly in PostgreSQL via `SUM`, `COUNT`, `CASE`, `ARRAY_AGG`, and `GROUP BY`.

## 2. Transaction & Concurrency Guarantees

- Entire reconciliation run executes in a single atomic transaction; any failure rolls back `ReconciliationRun`, `ReconciliationException`, `FinancialImpact`, `AuditLog`, and releases `pg_try_advisory_xact_lock` automatically.
- Compatible with Supabase PgBouncer transaction pooling (`NullPool`) because transaction-scoped advisory locks bind to the active transaction.
