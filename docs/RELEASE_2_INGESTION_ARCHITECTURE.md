# SWIFTSHIP — Release 2 Ingestion Architecture Plan

---

## R2-P0-02 — Chunked Bulk Ingestion With Prefetched Deduplication
- **Priority:** `P0`
- **Current behaviour:** `ingest_source_bytes()` (`backend/app/ingestion/pipeline.py`) processes every row sequentially inside a single SQLAlchemy `Session`, issuing per-row `RawRecord` insert, `SAVEPOINT`, duplicate `SELECT` / `IntegrityError` handling, and canonical `Order` / `TrackingEvent` / `Invoice` insert.
- **Evidence:**
  - `100` ERP CSV rows: `205.05 ms` (`487.7 rows/s`), **`725` SQL queries** (`7.25` queries/row).
  - `1,000` ERP CSV rows: `2,677.85 ms` (`373.4 rows/s`), **`7,111` SQL queries** (`7.11` queries/row).
  - At `10,000` rows over remote Supabase Transaction Pooler (`~15–25ms` RTT), `~71,000` sequential queries would exceed Vercel Function timeouts.
- **Root cause:** Row-by-row ORM inserts, per-row `SAVEPOINT`s, and unbatched duplicate lookups inside a growing `Session` identity map.
- **Proposed improvement:**
  1. Process parsed records in **500-row chunks**.
  2. For each chunk, validate & normalize in memory (pure Python/Pydantic — preserving exact quarantine reasons and FX conversion).
  3. Prefetch existing natural keys (`source_order_id`, `(carrier_code, source_event_id)`, `(carrier_code, source_invoice_id)`) in 1 `SELECT ... WHERE ... IN (...)` per chunk.
  4. Bulk-insert `RawRecord` rows (`INSERT ... RETURNING id`), then bulk-insert `QuarantineRecord` rows and canonical `Order` / `TrackingEvent` / `Invoice` rows (`INSERT ... ON CONFLICT DO NOTHING`).
  5. Fall back to row-level `SAVEPOINT`s **only** if a chunk encounters an unexpected `IntegrityError`.
  6. Call `session.expunge_all()` between chunks to keep memory `O(chunk_size)`.
- **Expected benefit:** Reduce `1,000`-row ingestion from `7,111` queries (`2.68s`) to `~20` queries (`< 250ms`), enabling `10,000`-row uploads to complete in `< 2.5s` even over remote Supabase.
- **Risks:** Chunk-level `ON CONFLICT` must still accurately classify `DUPLICATE` vs `CONFLICT` vs `QUARANTINED` counts. Mitigated by in-memory + prefetched key classification before insert.
- **Dependencies:** None (reuses existing `IngestionBatch`, `RawRecord`, `QuarantineRecord`, and canonical tables).
- **Acceptance criteria:** `1,000`-row ingestion executes `<= 30` SQL queries (`>= 2,000 rows/s` locally); `10,000`-row ingestion completes in `< 3s` locally; all existing Phase 2 quarantine, FX, and idempotency tests pass identically.
- **Measurement method:** Ingestion throughput benchmark (`100`, `1,000`, `5,000`, `10,000` rows) + SQL query counter.
