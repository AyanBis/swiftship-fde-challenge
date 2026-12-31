# SWIFTSHIP — Product Evolution Roadmap

**Audit Date:** 2026-12-31  
**Baseline:** `main` @ `fd1ab19`

This roadmap sequences the remediation of audited gaps and the evolution of SWIFTSHIP from an assignment-validated single-tenant platform into an enterprise multi-tenant Logistics Operations Intelligence SaaS.

---

## Phase 1 — Hardening, Security & CI Foundation (COMPLETED — Release 1)
**Goal:** Eliminate high-severity security/tooling gaps and establish automated quality gates without changing core domain behavior.

1. **Patch CVEs (`SEC-001`):** Upgraded `next@15.5.31`, `zod@4.6.7`, and backend `fastapi@0.170.8` / `python-multipart@0.0.37` / `python-dotenv@1.2.5` (`0` backend CVEs, `0` critical frontend CVEs).
2. **CI/CD & Non-Interactive Linting (`AUD-003`):** Configured ESLint 9 (`frontend/eslint.config.mjs`) and `.github/workflows/ci.yml`.
3. **Repository Hygiene (`AUD-002`):** Removed empty root placeholder directories (`src/`, `dashboard/`, `database/`, `tests/`, 0-byte `requirements.txt`) and gitignored `tsconfig.tsbuildinfo`.
4. **Public Read-Only UX Clarity (`AUD-001`):** Added `OperatorProvider`, `/api/v1/auth/status`, and read-only mode separation across `/dashboard`, `/ingestion`, `Topbar`, and `ExceptionDetailPanel`.
5. **Serverless Rate Limiting (`SEC-002`):** Implemented PostgreSQL-backed `rate_limit_buckets` with trusted-proxy IP resolution and graceful memory fallback.

---

## Phase 2 — Query Performance & Scalability (Weeks 3–4)
**Goal:** Remove `O(N)` memory and N+1 database bottlenecks before scaling beyond the 100-order seed baseline.

1. **Bulk Reconciliation Persistence (`PERF-001`):** Refactor `run_reconciliation()` to prefetch existing `exception_key` / `impact_key` sets in 2 queries and batch inserts, reducing 100-order cold runs from `285` queries to `<= 20`.
2. **SQL-Level Aggregations (`PERF-002`):** Move `build_financial_summary()` and `build_control_tower_summary()` groupings into PostgreSQL `GROUP BY` queries preserving `NUMERIC`/`Decimal`.
3. **Lean Exception List API + Server-Side Search (`PERF-003`):** Omit `evidence_json` by default from `GET /reconciliation/exceptions` and add server-side `q` search + `sort_by=exposure` pagination.
4. **Chunked Batch Ingestion (`TD-010`):** Batch-prefetch source keys per 500-row chunk in `ingest_source_bytes()` to keep 10,000-row uploads well within serverless timeouts.

---

## Phase 3 — Enterprise Auth, Rate Limiting & Policy Versioning (Weeks 5–7)
**Goal:** Support multi-operator workflows, verifiable audit attribution, and historical contract accuracy.

1. **Proxy-Aware Rate Limiting (`SEC-002`):** Key rate limits on `X-Forwarded-For` and add Vercel WAF / persistent token-bucket protection.
2. **Operator RBAC & Verified Audit Actor (`SEC-003`):** Replace shared `ADMIN_API_KEY` with scoped user authentication (`viewer`, `operator`, `admin`) and server-verified `AuditLog.actor`.
3. **Effective-Dated Carrier Policies & FX Lookup (`AUD-005`):** Add `effective_from`/`effective_to` to `carrier_policies` and date-matched `fx_rates` lookup per `invoice_date`.

---

## Phase 4 — Enterprise Intelligence & Multi-Tenant SaaS (Weeks 8–12)
**Goal:** Transform SWIFTSHIP into a multi-customer operational control tower.

1. **Multi-Tenant Isolation (`AUD-004`):** Add `organizations`/`tenants`, `tenant_id` scoped constraints, and PostgreSQL RLS tenant policies.
2. **Carrier Scorecard & SLA Trend Analytics:** Track carrier on-time %, overcharge rate, and dispute recovery rate across rolling 7/30/90-day windows.
3. **Automated Dispute Packet & Webhook Connectors:** Export carrier-ready dispute CSV/PDF packets with linked invoice/tracking evidence and support signed webhook ingestion endpoints for live ERP/carrier feeds.
4. **Component Unit Test Coverage (`TD-012`):** Expand Vitest coverage across dashboard charts, detail drawers, and health hooks.
