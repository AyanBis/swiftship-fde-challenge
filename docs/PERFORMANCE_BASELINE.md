# SWIFTSHIP — Performance & Reliability Baseline

**Audit Date:** 2026-12-31  
**Local Benchmark DB:** PostgreSQL (`swiftship_test`, 100 orders, 285 tracking events, 99 invoices)  
**Live Target:** `https://swiftship-fde-challenge.vercel.app`

---

## 1. Observed Benchmark Measurements

### Local Isolated PostgreSQL Benchmark (`127.0.0.1:5432/swiftship_test`)
| Operation | Execution Time | SQL Queries Executed | Notes |
|---|---|---|---|
| `run_reconciliation()` (cold, creates 48 exceptions) | `78.47 ms` | `285` | Per-exception `SELECT` + `SAVEPOINT` + `INSERT` + `SELECT FinancialImpact` |
| `run_reconciliation()` (rerun, 0 new exceptions) | `19.68 ms` | `65` | Per-exception `SELECT ReconciliationException` check |
| `build_financial_summary()` | `3.07 ms` | `10` | Loads all `ReconciliationException` & `FinancialImpact` rows into Python |
| `build_control_tower_summary()` | `4.85 ms` | `9` | Loads exception/impact/batch timestamps into Python |

### Live Production Endpoint Latency & Payload Sizes (`https://swiftship-fde-challenge.vercel.app`)
| Endpoint | HTTP Status | Total Time | Response Size |
|---|---|---|---|
| `GET /api/health` | `200` | `0.670 s` | `124 B` |
| `GET /api/health/db` | `200` | `1.155 s` | `145 B` |
| `GET /api/v1/reconciliation/summary` | `200` | `1.695 s` | `2,943 B` |
| `GET /api/v1/diagnostics/control-tower` | `200` | `1.538 s` | `854 B` |
| `GET /api/v1/reconciliation/exceptions?limit=50` | `200` | `1.252 s` | `53,206 B` (`53.2 KB`) |

### Frontend Production Build Bundle Sizes (`next build`)
| Route | Page JS | First Load JS |
|---|---|---|
| `/` | `136 B` | `106 kB` |
| `/dashboard` | `105 kB` | `222 kB` (includes `recharts`) |
| `/exceptions` | `3.69 kB` | `125 kB` |
| `/investigations` | `2.33 kB` | `120 kB` |
| `/ingestion` | `4.91 kB` | `118 kB` |
| `/data-quality` | `4.73 kB` | `118 kB` |
| `/financials` | `4.06 kB` | `117 kB` |
| `/audit` | `4.06 kB` | `117 kB` |
| `/settings` | `3.88 kB` | `117 kB` |
| Shared JS chunks | — | `106 kB` |

---

## 2. Performance & Reliability Findings

### PERF-001 — N+1 Queries and Full-Table In-Memory Loading in `run_reconciliation()`
- **Finding ID:** `PERF-001`
- **Severity:** `High`
- **Affected files/modules:** `backend/app/reconciliation/engine.py` (lines 55-139)
- **Evidence:** `run_reconciliation()` executes `session.scalars(select(Order)).all()`, `select(TrackingEvent).all()`, and `select(Invoice).all()` with no batch/window scoping, then iterates over `detected` executing `session.scalar(select(ReconciliationException).where(...))` and `session.scalar(select(FinancialImpact).where(...))` per item (`285` SQL queries on 100 orders; `65` on idempotent rerun).
- **Business impact:** At `10,000+` orders, reconciliation will trigger tens of thousands of round-trip queries to Supabase over the network, risking Vercel function timeouts and memory pressure.
- **Technical impact:** `O(N)` memory footprint and `O(E)` database round-trips (`E` = detected exceptions).
- **Recommended correction:** Prefetch existing `exception_key` and `impact_key` sets in 2 bulk `SELECT` queries, and bulk-insert new exceptions/impacts (or chunked `INSERT ... ON CONFLICT DO NOTHING`). Add optional incremental scoping by updated orders/batches.
- **Dependencies:** None.
- **Estimated implementation effort:** `2-3 days`
- **Acceptance criteria:** Cold reconciliation on 100 orders drops from `285` SQL queries to `<= 20` queries; 10,000-order synthetic benchmark completes in `< 3s`.

### PERF-002 — Python-Side Full-Table Aggregation in Financial Summary & Control Tower
- **Finding ID:** `PERF-002`
- **Severity:** `Medium`
- **Affected files/modules:** `backend/app/reconciliation/intelligence.py` (`build_financial_summary`), `backend/app/diagnostics/control_tower.py` (`build_control_tower_summary`)
- **Evidence:** Both functions pull full `ReconciliationException` and `FinancialImpact` row sets into Python memory to sum exposures and group by category, carrier, and tier.
- **Business impact:** Dashboard load latency (`1.54s-1.70s` currently) will degrade linearly as historical exceptions accumulate over months of operations.
- **Technical impact:** Unbounded `SELECT *` memory growth on serverless Python functions.
- **Recommended correction:** Push `SUM`, `COUNT`, and `GROUP BY` aggregations into PostgreSQL SQL queries returning compact aggregate tuples, keeping `Decimal` precision via `NUMERIC`.
- **Dependencies:** None.
- **Estimated implementation effort:** `1-2 days`
- **Acceptance criteria:** `build_financial_summary()` and `build_control_tower_summary()` execute SQL `GROUP BY` aggregations with `O(1)` memory relative to total exception count and identical `Decimal` outputs.

### PERF-003 — `/exceptions` List Endpoint Embeds Full `evidence_json` Payload Per Row
- **Finding ID:** `PERF-003`
- **Severity:** `Medium`
- **Affected files/modules:** `backend/app/api/routes/reconciliation.py` (`_serialize_exception`, lines 56-85), `frontend/app/exceptions/page.tsx` (`limit: 200`)
- **Evidence:** `GET /api/v1/reconciliation/exceptions?limit=50` returns `53,206 B` (`~1.06 KB/row`) because full `evidence_json` blobs are serialized for every list item, even though `ExceptionsPage` fetches `getExceptionDetail(id)` when a row is clicked. With `limit: 200`, list responses can exceed `200 KB`.
- **Business impact:** Slower table rendering and higher bandwidth consumption on mobile/remote networks.
- **Technical impact:** Over-fetching JSONB columns on paginated list views.
- **Recommended correction:** Omit or make `evidence_json` optional (`include_evidence: bool = False`) on the list endpoint while keeping it on `GET /exceptions/{id}`, and add server-side search (`q`) + `sort_by=exposure` pagination instead of client-side filtering over `limit: 200`.
- **Dependencies:** Minor frontend type/API update.
- **Estimated implementation effort:** `1 day`
- **Acceptance criteria:** List payload size drops by `> 60%`, and search/sort operates server-side across all pages.

### PERF-004 — `NullPool` Serverless Cold-Start + Cross-Region RTT Overhead
- **Finding ID:** `PERF-004`
- **Severity:** `Low`
- **Affected files/modules:** `backend/app/database/session.py` (lines 20-34)
- **Evidence:** Live `/api/health` responds in `0.67s` while `/api/health/db` takes `1.15s` (`+0.48s` for `SELECT 1` via `NullPool` TCP+TLS handshake to Supabase Transaction Pooler).
- **Business impact:** Every serverless invocation pays a fresh connection handshake cost to Supabase port `6543`.
- **Technical impact:** `NullPool` is intentional and required for Vercel serverless + PgBouncer transaction mode, so minimizing queries per request (`PERF-001`, `PERF-002`) is the highest-leverage mitigation.
- **Recommended correction:** Co-locate Vercel serverless region (`iad1` / `us-east-1` or matching Supabase region) and reduce per-request SQL round trips.
- **Dependencies:** Vercel project region configuration.
- **Estimated implementation effort:** `0.5 days`
- **Acceptance criteria:** Region alignment verified and `/api/health/db` P95 latency documented.
