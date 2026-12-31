# SWIFTSHIP — Release 2 Implementation Roadmap

**Baseline:** `main` @ `582359e0950e72a3d97daf3454c3318026b491ca`

---

## Milestone 1 — Reconciliation & Database Core (COMPLETED — `feat/release-2-m1-reconciliation-optimization`)
1. **Bulk Reconciliation Persistence (`R2-P0-01`):** Prefetched `exception_key` & `impact_key` sets, chunked `pg_insert(...).on_conflict_do_nothing(...).returning(...)`, and `pg_try_advisory_xact_lock` (`R2-P2-02`) — `10k` cold queries reduced from `56,019` to `25`.
2. **SQL-Level Aggregations (`R2-P1-01`):** Moved `build_financial_summary()` and `rank_top_three_fixes_sql()` into PostgreSQL `GROUP BY` queries preserving `Decimal` precision (`272.1ms` -> `24.8ms` at `10k`).
3. **Composite Indexes (`R2-P1-03`):** Added Alembic migration `c3d4e5f6a7b8` (`ix_exceptions_detected_at`, `ix_exceptions_carrier_detected`, `ix_exceptions_status_detected`) — `EXPLAIN` latency reduced from `1.532ms` to `0.035ms`.
4. **Parity Gate:** Verified `48` exceptions / `$1,196.8080` exact parity and advisory-lock concurrency recovery.

## Milestone 2 — Chunked Bulk Ingestion (`P0-02`) (COMPLETED — `feat/release-2-m1-reconciliation-optimization`)
1. **500-Row Chunked Pipeline (`R2-P0-02`):** Batch-prefetch natural keys & FX rate cache per batch/chunk, bulk-insert `RawRecord`, `QuarantineRecord`, and canonical rows (`pg_insert`) with row-level `SAVEPOINT` fallback on unexpected `IntegrityError` conflicts.
2. **Throughput Gate:** Verified `1,000`-row ingestion in `33` SQL queries (down from `~7,111`), plus all Phase 2 quarantine/FX/idempotency tests passing (`60/60` pytest).

## Milestone 3 — API & Frontend Performance (`P1-02`, `P2-01`) (COMPLETED — `feat/release-2-m1-reconciliation-optimization`)
1. **Lean Exception List API (`R2-P1-02`):** Added `include_evidence=false` default, server-side `q` search, and `sort_by=detected_at|exposure_desc|exposure_asc`.
2. **Frontend Optimization (`R2-P2-01`):** Updated `/exceptions` to server-side pagination (`limit=50`, Prev/Next) and dynamically imported `ExposureCharts` (`recharts`) on `/dashboard` (`ssr: false` with fixed-height skeleton). Verified with Vitest (`4/4`), `next build`, and Playwright E2E (`7/7`).

## Milestone 4 — Scale Testing & Acceptance
1. Execute `100` / `1,000` / `10,000` / `50,000` synthetic scale benchmarks and concurrency tests.
2. Run full CI, Playwright E2E, and email grounding regression before Release 2 merge.
