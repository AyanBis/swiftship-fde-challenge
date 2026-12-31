# SWIFTSHIP — Release 2 Implementation Roadmap

**Baseline:** `main` @ `582359e0950e72a3d97daf3454c3318026b491ca`

---

## Milestone 1 — Reconciliation & Database Core (COMPLETED — `feat/release-2-m1-reconciliation-optimization`)
1. **Bulk Reconciliation Persistence (`R2-P0-01`):** Prefetched `exception_key` & `impact_key` sets, chunked `pg_insert(...).on_conflict_do_nothing(...).returning(...)`, and `pg_try_advisory_xact_lock` (`R2-P2-02`) — `10k` cold queries reduced from `56,019` to `25`.
2. **SQL-Level Aggregations (`R2-P1-01`):** Moved `build_financial_summary()` and `rank_top_three_fixes_sql()` into PostgreSQL `GROUP BY` queries preserving `Decimal` precision (`272.1ms` -> `24.8ms` at `10k`).
3. **Composite Indexes (`R2-P1-03`):** Added Alembic migration `c3d4e5f6a7b8` (`ix_exceptions_detected_at`, `ix_exceptions_carrier_detected`, `ix_exceptions_status_detected`) — `EXPLAIN` latency reduced from `1.532ms` to `0.035ms`.
4. **Parity Gate:** Verified `48` exceptions / `$1,196.8080` exact parity and advisory-lock concurrency recovery.

## Milestone 2 — Chunked Bulk Ingestion (`P0-02`)
1. **500-Row Chunked Pipeline (`R2-P0-02`):** Batch-prefetch natural keys per chunk, bulk-insert `RawRecord`, `QuarantineRecord`, and canonical rows with `session.expunge_all()` between chunks and row-level `SAVEPOINT` fallback on unexpected chunk conflicts.
2. **Throughput Gate:** Verify `1,000`-row ingestion `<= 30` queries (`< 300ms`) and all Phase 2 quarantine/FX/idempotency tests pass.

## Milestone 3 — API & Frontend Performance (`P1-02`, `P2-01`)
1. **Lean Exception List API (`R2-P1-02`):** Add `include_evidence=false` default, server-side `q` search, and `sort_by=exposure_desc`.
2. **Frontend Optimization (`R2-P2-01`):** Update `/exceptions` to server-side pagination (`limit=50`) and dynamically import `ExposureCharts` (`recharts`) on `/dashboard`.

## Milestone 4 — Scale Testing & Acceptance
1. Execute `100` / `1,000` / `10,000` / `50,000` synthetic scale benchmarks and concurrency tests.
2. Run full CI, Playwright E2E, and email grounding regression before Release 2 merge.
