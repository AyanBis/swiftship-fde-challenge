# SWIFTSHIP — Final Hardening & Reviewer Submission Guide

## 1. Public Reviewer Experience (`https://swiftship-fde-challenge.vercel.app`)
Verified in a clean headless Chromium session without an operator `X-API-Key`:
- **Dashboard (`/dashboard`):** Loads in `Public Viewer` mode (`API: Online`, `DB: Connected`), displaying server-computed metrics (`48` exceptions, `$1,196.8080` exposure) with zero console errors and HTTP `200` on `/api/health`, `/api/health/db`, `/api/v1/reconciliation/summary`, `/api/v1/diagnostics/control-tower`, and `/api/v1/reconciliation/exceptions`.
- **Exceptions & Investigations (`/exceptions`, `/investigations`):** Loads `48 of 48` persisted exceptions, opens the side-by-side ERP / tracking / invoice evidence panel on click, and renders `/investigations` cleanly.
- **Important Deployment Note:** Production Vercel (`https://swiftship-fde-challenge.vercel.app`) currently serves `main` (pre-Release 1/2 merge). Before merging Release 2 to `main`, apply Alembic migrations `a1b2c3d4e5f6`, `b2c3d4e5f6a7`, and `c3d4e5f6a7b8` to production Supabase (following a Supabase backup).

## 2. Hardening Verification Summary

| Check | Scope Verified | Result |
|---|---|---|
| **Server-side filters & pagination** | `carrier_code`, `customer_tier`, `exception_category`, `status`, `q`, `sort_by`, combined filters, pagination boundaries, empty results, and UI `offset` reset on filter change | **PASS** (`test_complete_server_side_filters_pagination_and_empty_results`) |
| **10,000-record ingestion** | 10,000-row ERP CSV (`9,800` valid, `100` duplicate, `100` quarantined) | **PASS** (`159` SQL queries, `21.955s` with `tracemalloc`, `35.87 MB` peak Python memory) |
| **Financial & operational edge cases** | Missing FX (`ZZZ`), zero-value invoice (`0.00`), negative credit (`-15.00`), duplicate invoice, duplicate tracking event, out-of-order tracking, `+05:30` timezone normalization, post-resolution idempotency | **PASS** (`test_financial_and_operational_edge_cases`) |
| **Security & API abuse** | Invalid `X-API-Key` (`401`), SQL injection in `q` (parameterized `200` with `0` matches), malformed JSON (`400`, no stack trace/secrets), `> 4 MB` upload (`413`) | **PASS** (`test_security_abuse_sqli_malformed_and_error_redaction`) |
| **Migration chain & rollback** | `ff31dad23d37 -> 32f984b4cea4 -> a1b2c3d4e5f6 -> b2c3d4e5f6a7 -> c3d4e5f6a7b8` and `downgrade 32f984b4cea4 -> upgrade head` on isolated PostgreSQL | **PASS** (`c3d4e5f6a7b8 (head)`) |
| **Dashboard exposure semantics** | Explicitly separates **Cumulative Identified Exposure**, **Outstanding Unresolved Exposure**, and **Resolved Exposure** | **PASS** (Playwright E2E `7 passed`) |

## 3. Full Regression Baseline
- **Backend Pytest:** `64 passed, 4 warnings` (`test_final_hardening_pass.py`, `test_release2_m2_m3.py`, `test_release2_m1_optimization.py`, and all Phase 0–3 / Release 1 suites).
- **Financial Baseline:** `48` exceptions, `$1,196.8080` identified exposure (`$511.8080` historical disputed billing / AP recovery, `$685.0000` illustrative SLA penalty exposure, `10` non-financial operational risks).
- **Frontend:** `eslint .`, `tsc --noEmit`, `vitest run` (`4 passed`), `next build`, and Playwright E2E (`7 passed`).

## 4. Dependency Security Status
- **Frontend (`npm audit`):** Upgraded `jsdom` to `29.1.1`, eliminating both high-severity `jsdom` and `parse5` advisories (`npm ci --dry-run`, ESLint, `tsc --noEmit`, Vitest `4/4`, and `next build` all pass). Remaining `2` advisories (`next@15.5.31` moderate + its bundled build-time `postcss@8.4.31` high) require a `next@16.5.3` major-version upgrade, deferred per the release freeze / no-major-upgrade policy; top-level `@tailwindcss/postcss@4.3.5` already uses patched `postcss@8.5.35`, and Next's bundled `postcss` only processes trusted local CSS at build time.
- **Backend (`pip check`):** `No broken requirements found.`

## 5. Reviewer Demo Walkthrough (No API Key Required)
1. **Overview (`/dashboard`):** Confirm `Public Viewer` badge, `API: Online`, `DB: Connected`, `48` exceptions, `$1,196.8080` **Cumulative Identified Exposure**, **Outstanding Unresolved Exposure**, **Resolved Exposure**, and `9.75-day` observation-window disclosure.
2. **Exceptions (`/exceptions`):** Filter by `carrier_code`, `customer_tier`, `exception_category`, `status`, or search `q`; click any row to inspect linked ERP, tracking, and invoice evidence.
3. **Investigations (`/investigations`):** Review the top-3 diagnosed exceptions and ready-to-send customer/carrier emails grounded in PostgreSQL records.
4. **Financials & Data Quality (`/financials`, `/data-quality`, `/audit`):** Inspect AP recovery vs illustrative SLA penalty exposure, `17` quarantined records with exact failure codes, and immutable lifecycle/ingestion audit logs.

## 6. Submission & Reference Index
- **VP Operations Handover:** `docs/CUSTOMER_HANDOVER.md`
- **Architecture & System Design:** `docs/SYSTEM_DESIGN.md`
- **Assignment Traceability:** `docs/ANTBOX_REQUIREMENT_TRACEABILITY_FINAL.md`
- **Financial Methodology:** `docs/RECONCILIATION_METHODOLOGY.md`
- **Customer Emails & Top 3 Diagnoses:** `docs/CUSTOMER_EMAILS.md`, `docs/TOP_THREE_DIAGNOSES.md`

## 7. Production Rollout & Rollback Procedure (Pending Explicit Approval)
1. **Backup:** Create a manual Supabase snapshot / `pg_dump` before running migrations.
2. **Migrate:** Run `alembic upgrade head` using `DIRECT_DATABASE_URL` (port `5432` / Session Pooler) to apply `a1b2c3d4e5f6 -> b2c3d4e5f6a7 -> c3d4e5f6a7b8` in order.
3. **Verify Config:** Confirm production `ADMIN_API_KEY`, restricted `CORS_ORIGINS`, `APP_ENV=production`, `DATABASE_URL` (transaction pooler), and `BLOB_READ_WRITE_TOKEN`.
4. **Deploy & Accept:** Merge Release 2 PR into `main`, verify Vercel serves the merged commit, and verify `/api/health`, `/api/health/db`, rate limiting, and `$1,196.8080` / `48`-exception baseline.
5. **Rollback:** If rollback to pre-Release 1/2 schema is required, run `alembic downgrade 32f984b4cea4` (drops `ix_exceptions_*` indexes and `rate_limit_buckets` cleanly without touching core logistics or financial tables).
