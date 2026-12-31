# SWIFTSHIP — Technical Debt Register

**Audit Date:** 2026-12-31  
**Baseline:** `main` @ `fd1ab19`

This register consolidates code, dependency, architecture, operational, and testing debt observed during the Phase 0 comprehensive audit. Cross-references to `SEC-*` and `PERF-*` findings are maintained in `docs/SECURITY_REVIEW.md` and `docs/PERFORMANCE_BASELINE.md`.

| ID | Severity | Area | Summary | Effort |
|---|---|---|---|---|
| `TD-001` (`PERF-001`) | `High` | Reconciliation Engine | **RESOLVED (Release 2 M1):** Key prefetching + chunked `INSERT ... ON CONFLICT ... RETURNING` + `pg_try_advisory_xact_lock` (`56,019` -> `25` queries at `10k`) | `Done` |
| `TD-002` (`SEC-001`) | `High` | Frontend Dependencies | **RESOLVED (Release 1):** Upgraded `next@15.5.31`, `zod@4.6.7`, and backend `fastapi@0.170.8` / `python-multipart@0.0.37` / `python-dotenv@1.2.5` | `Done` |
| `TD-003` (`AUD-003`) | `High` | Tooling / CI | **RESOLVED (Release 1):** Configured non-interactive ESLint 9 (`eslint.config.mjs`) and `.github/workflows/ci.yml` | `Done` |
| `TD-004` (`SEC-002`) | `Medium` | Security / Rate Limit | **RESOLVED (Release 1):** PostgreSQL-backed `rate_limit_buckets` + trusted-proxy IP resolution + memory fallback | `Done` |
| `TD-005` (`PERF-002`) | `Medium` | Intelligence / Diagnostics | **RESOLVED (Release 2 M1):** `build_financial_summary` & `build_control_tower_summary` use PostgreSQL SQL `SUM`/`COUNT`/`GROUP BY` (`272.1ms` -> `24.8ms` at `10k`) | `Done` |
| `TD-006` (`PERF-003`) | `Medium` | API Payloads | **RESOLVED (Release 2 M3):** `/exceptions` defaults to `include_evidence=false`, with server-side `q` search, `sort_by`, and `limit=50` pagination | `Done` |
| `TD-007` (`AUD-001`) | `Medium` | Frontend UX | **RESOLVED (Release 1):** `OperatorProvider` + `Topbar` / `/dashboard` / `/ingestion` / `ExceptionDetailPanel` read-only separation | `Done` |
| `TD-008` (`AUD-005`) | `Medium` | Domain Data Model | `carrier_policies` and `fx_rates` lack effective date-range matching per transaction date | `2-3 days` |
| `TD-009` (`AUD-004`) | `Medium` | Multi-Tenancy | Schema lacks `tenant_id` / `organization_id` isolation | `5-8 days` |
| `TD-010` | `Low` | Ingestion Pipeline | **RESOLVED (Release 2 M2):** 500-row chunked bulk ingestion with key/FX prefetching and `SAVEPOINT` fallback (`1,000` rows in `33` queries) | `Done` |
| `TD-011` (`AUD-002`) | `Low` | Repo Hygiene | **RESOLVED (Release 1):** Removed empty root placeholders (`src/`, `dashboard/`, `database/`, `tests/`, 0-byte `requirements.txt`) & untracked `tsconfig.tsbuildinfo` | `Done` |
| `TD-012` | `Low` | Testing | Added `operator-mode.test.tsx` (4 Vitest tests total); expand component coverage further in Release 2+ | `1.5 days` |

---

## Detailed Debt Entries (Not Covered in Security/Performance Docs)

### TD-010 — Synchronous Request-Path Ingestion Processing for Up to 10,000 Rows
- **Finding ID:** `TD-010`
- **Severity:** `Low`
- **Affected files/modules:** `backend/app/ingestion/parser.py` (`MAX_RECORDS_PER_BATCH = 10_000`), `backend/app/ingestion/pipeline.py` (`ingest_source_bytes`, lines 43-100)
- **Evidence:** `parser.py` permits up to `10,000` records per upload (`4 MB` max). `ingest_source_bytes` parses, normalizes, and inserts every row sequentially inside the FastAPI request handler with per-row `RawRecord` / `Order` / `TrackingEvent` / `Invoice` writes.
- **Business impact:** Large valid batches approaching `10,000` rows over a remote Supabase Transaction Pooler could approach Vercel serverless function timeout limits.
- **Technical impact:** Row-by-row ORM inserts over network RTT to Supabase scale linearly (`O(N)` round trips) when `SAVEPOINT` / `IntegrityError` handling runs per row.
- **Recommended correction:** Batch-prefetch existing keys (`source_event_id`, `source_order_id`, `source_invoice_id`) per chunk (e.g., 500 rows) and use bulk `INSERT ... ON CONFLICT DO NOTHING` where safe, falling back to row-level savepoints only on chunk conflict.
- **Dependencies:** None.
- **Estimated implementation effort:** `2-3 days`
- **Acceptance criteria:** Ingesting a `5,000`-row CSV/JSON batch completes in `< 5s` against remote PostgreSQL with identical quarantine and duplicate-count semantics.

### TD-012 — Sparse Frontend Component & Hook Unit Test Coverage
- **Finding ID:** `TD-012`
- **Severity:** `Low`
- **Affected files/modules:** `frontend/tests/unit/api-client.test.ts` (2 tests), `frontend/components/`, `frontend/hooks/use-system-health.ts`
- **Evidence:** `vitest run` executes only `1` test file (`2` tests for `apiFetch`). Zero unit tests cover `ExposureCharts`, `ExceptionDetailPanel`, `useSystemHealth`, or page filter/sort logic.
- **Business impact:** UI regressions in filtering, chart formatting, or error banners rely solely on manual inspection or full Playwright E2E runs.
- **Technical impact:** Refactoring frontend components lacks fast component-level regression feedback.
- **Recommended correction:** Add Vitest + React Testing Library specs for `ExceptionDetailPanel`, `ExposureCharts`, `ExceptionsPage` filter/sort state, and `useSystemHealth`.
- **Dependencies:** Add `@testing-library/react` to `frontend/devDependencies`.
- **Estimated implementation effort:** `2 days`
- **Acceptance criteria:** Core dashboard components and hooks have `>= 80%` unit test coverage under `npm run test`.
