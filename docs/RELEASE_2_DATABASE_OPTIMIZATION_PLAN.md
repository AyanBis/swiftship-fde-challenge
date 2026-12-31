# SWIFTSHIP — Release 2 Database & Reconciliation Optimization Plan

---

## R2-P0-01 — Eliminate N+1 Queries & Row-by-Row Saves in `run_reconciliation()`
- **Priority:** `P0`
- **Current behaviour:** `run_reconciliation()` (`backend/app/reconciliation/engine.py`) loads all `orders`, `tracking_events`, and `invoices` into memory, then loops over every `DetectedException` executing `SELECT` on `ReconciliationException`, opening a `SAVEPOINT` (`begin_nested()`), inserting `ReconciliationException`, flushing, and executing `SELECT` on `FinancialImpact`.
- **Evidence:** At `10,000` orders (`9,667` exceptions), cold reconciliation executes **`56,019` SQL queries (`15,912.4 ms` local)**; warm rerun executes **`9,684` SQL queries (`3,680.6 ms`)**.
- **Root cause:** Per-exception existence checks and per-row `SAVEPOINT` + `flush()` inside the persistence loop (`~5.8` queries per new exception).
- **Proposed improvement:**
  1. Prefetch existing `exception_key` and `impact_key` sets in 2 bulk `SELECT` queries (`SELECT exception_key FROM exceptions`, `SELECT impact_key FROM financial_impacts`).
  2. Filter `detected` in Python to new keys only, and bulk-insert `exceptions` and `financial_impacts` in chunked batches (e.g., `1,000` rows per `INSERT ... ON CONFLICT DO NOTHING` / `RETURNING`).
  3. Acquire a transaction-scoped `pg_advisory_xact_lock` (`R2-P2-02`) to prevent concurrent reconciliation runs from racing.
- **Expected benefit:** Reduce `10,000`-order cold reconciliation from `56,019` queries (`15.9s`) to `< 30` queries (`< 1.5s`), and warm rerun from `9,684` queries (`3.7s`) to `< 15` queries (`< 300ms`).
- **Risks:** Bulk insert errors would abort a chunk if duplicate keys race without `ON CONFLICT DO NOTHING`. Mitigated by `ON CONFLICT DO NOTHING` + advisory lock.
- **Dependencies:** None (no schema change required).
- **Acceptance criteria:** Cold `10,000`-order reconciliation executes `<= 35` SQL queries; `100`-order baseline produces exact `48` exceptions and `$1,196.8080` exposure.
- **Measurement method:** SQLAlchemy `before_cursor_execute` counter + wall-time benchmark on `100`, `1,000`, and `10,000` orders.

---

## R2-P1-01 — Push Financial Summary & Control Tower Aggregations into PostgreSQL SQL
- **Priority:** `P1`
- **Current behaviour:** `build_financial_summary()` (`intelligence.py`) and `build_control_tower_summary()` (`control_tower.py`) execute `SELECT * FROM exceptions` and `SELECT * FROM financial_impacts`, then loop in Python to sum `exposure_amount` and group by category, carrier, tier, and impact type.
- **Evidence:** At `10,000` orders, Python `build_financial_summary()` takes **`272.1 ms`**, whereas PostgreSQL `HashAggregate` over `financial_impacts JOIN exceptions` takes **`4.271 ms`** (`63.7x` faster).
- **Root cause:** Full-table ORM hydration instead of SQL `SUM()` / `COUNT()` / `GROUP BY`.
- **Proposed improvement:** Replace full-table Python loops with SQLAlchemy `func.sum()` / `func.count()` `GROUP BY` queries returning `Decimal` (`NUMERIC(14, 4)`), preserving exact `Decimal` precision and deterministic top-3 ranking.
- **Expected benefit:** `> 20x` speedup on `/api/v1/reconciliation/summary` and `O(1)` serverless Python memory as exceptions grow.
- **Risks:** Subtle rounding or `NULL` `COALESCE` differences. Mitigated by side-by-side Decimal parity tests against the current implementation.
- **Dependencies:** None.
- **Acceptance criteria:** `build_financial_summary()` produces bit-for-bit identical JSON on the 100-order baseline (`$1,196.8080`, `$511.8080`, `$685.0000`) and completes in `< 15 ms` at `10,000` orders.
- **Measurement method:** Parity test suite + `10,000`-order benchmark.

---

## R2-P1-03 — Add Composite Indexes for Exception Filtering & Ordering
- **Priority:** `P1`
- **Current behaviour:** `exceptions` has single-column indexes on `carrier_code`, `status`, `exception_category`, `severity`, and no index on `detected_at`.
- **Evidence:** `EXPLAIN ANALYZE` on `WHERE carrier_code = 'DHL' ORDER BY detected_at DESC LIMIT 50` at `10,000` orders performs a `Bitmap Index Scan` + `Sort` across `867` heap blocks (`3,167` rows).
- **Root cause:** Missing composite `(carrier_code, detected_at DESC)`, `(status, detected_at DESC)`, and `(detected_at DESC)` indexes.
- **Proposed improvement:** Add Alembic migration creating `ix_exceptions_detected_at`, `ix_exceptions_carrier_detected`, and `ix_exceptions_status_detected`.
- **Expected benefit:** Index-only / backwards index scan for paginated UI tables (`LIMIT 50`) without sorting thousands of heap rows.
- **Risks:** Minor write amplification on exception insert (`< 2%`).
- **Dependencies:** Controlled Alembic migration.
- **Acceptance criteria:** `EXPLAIN ANALYZE` shows `Index Scan` without `top-N heapsort` on default/filtered list queries.
- **Measurement method:** `EXPLAIN (ANALYZE, BUFFERS)` on `10,000`-order dataset.
