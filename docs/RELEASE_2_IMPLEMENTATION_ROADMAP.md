# SWIFTSHIP — Release 2 Implementation Roadmap

**Baseline:** `main` @ `582359e0950e72a3d97daf3454c3318026b491ca`

---

## Milestone 1 — Reconciliation & Database Core (`P0-01`, `P1-01`, `P1-03`, `P2-02`)
1. **Bulk Reconciliation Persistence (`R2-P0-01`):** Prefetch `exception_key` & `impact_key` sets, bulk-insert new exceptions/impacts, and add `pg_advisory_xact_lock` (`R2-P2-02`).
2. **SQL-Level Aggregations (`R2-P1-01`):** Move `build_financial_summary()` and `build_control_tower_summary()` groupings into PostgreSQL `GROUP BY` queries preserving `Decimal` precision.
3. **Composite Indexes (`R2-P1-03`):** Add Alembic migration for `(carrier_code, detected_at DESC)`, `(status, detected_at DESC)`, and `(detected_at DESC)` on `exceptions`.
4. **Parity Gate:** Verify `48` exceptions / `$1,196.8080` parity and `10k`-order target (`< 1.5s`, `<= 35` queries).

## Milestone 2 — Chunked Bulk Ingestion (`P0-02`)
1. **500-Row Chunked Pipeline (`R2-P0-02`):** Batch-prefetch natural keys per chunk, bulk-insert `RawRecord`, `QuarantineRecord`, and canonical rows with `session.expunge_all()` between chunks and row-level `SAVEPOINT` fallback on unexpected chunk conflicts.
2. **Throughput Gate:** Verify `1,000`-row ingestion `<= 30` queries (`< 300ms`) and all Phase 2 quarantine/FX/idempotency tests pass.

## Milestone 3 — API & Frontend Performance (`P1-02`, `P2-01`)
1. **Lean Exception List API (`R2-P1-02`):** Add `include_evidence=false` default, server-side `q` search, and `sort_by=exposure_desc`.
2. **Frontend Optimization (`R2-P2-01`):** Update `/exceptions` to server-side pagination (`limit=50`) and dynamically import `ExposureCharts` (`recharts`) on `/dashboard`.

## Milestone 4 — Scale Testing & Acceptance
1. Execute `100` / `1,000` / `10,000` / `50,000` synthetic scale benchmarks and concurrency tests.
2. Run full CI, Playwright E2E, and email grounding regression before Release 2 merge.
