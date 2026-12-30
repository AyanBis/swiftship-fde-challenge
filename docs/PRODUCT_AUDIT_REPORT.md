# SWIFTSHIP — Product & Architecture Audit Report

**Audit Date:** 2026-12-31  
**Target Repository:** `https://github.com/AyanBis/swiftship-fde-challenge`  
**Target Branch / HEAD:** `main` @ `fd1ab19` (deployed production build from `f231f45`)  
**Production URL:** `https://swiftship-fde-challenge.vercel.app`  
**Scope:** Read-only evidence-driven audit of architecture, backend, frontend, data/financial integrity, testing, and production deployment.

---

## 1. Executive Summary

SWIFTSHIP is a modular-monolith Logistics Operations Intelligence and Financial Reconciliation Platform built with Next.js 15.1.6 (`frontend/`), FastAPI 0.115.6 (`backend/`), SQLAlchemy 2.0.36 + Alembic 1.14.0, Supabase PostgreSQL (`rwiytqsmyuxiaopuzklu`, revision `32f984b4cea4`), and Private Vercel Blob storage (`swiftship-blob`).

The core AntBox FDE assignment capabilities—idempotent 3-source ingestion with quarantine, deterministic `Decimal`/`NUMERIC` reconciliation across 4 exception categories, FX normalization, financial exposure attribution (`48` exceptions, `$1,196.8080` USD across `38` `financial_impacts`), Control Tower diagnostics, and live public dashboard—are **implemented, deployed, and verified**.

However, transitioning SWIFTSHIP from an assignment-ready demonstration into an enterprise multi-tenant SaaS product exposes **13 concrete findings** across UX/operator boundary clarity, full-table in-memory reconciliation scaling, serverless rate-limiting, dependency CVEs (`next` 15.1.6, `zod` <4.6.6), unconfigured linting/CI, and single-tenant schema constraints.

---

## 2. Verified Baseline Snapshot

| Dimension | Verified Result |
|---|---|
| Backend Pytest (`swiftship_test`) | `50 passed, 0 failed` in `4.05s` (local PostgreSQL) |
| Frontend TypeScript (`tsc --noEmit`) | `0` errors |
| Frontend Vitest (`vitest run`) | `1` file, `2 passed` in `459ms` |
| Frontend Next.js Production Build | `12/12` static pages compiled (`106 kB` shared JS; `/dashboard` `222 kB` First Load JS) |
| Live Supabase Read-Only Baseline | `48` exceptions, `38` financial impacts, `$1,196.8080` USD |
| Live Production Health (`vercel.app`) | `/api/health` `200` (`0.67s`, `124B`), `/api/health/db` `200` (`1.15s`, `145B`) |
| Live Production Summary & Control Tower | `/summary` `200` (`1.70s`, `2,943B`), `/control-tower` `200` (`1.54s`, `854B`) |

---

## 3. Architecture & Domain Findings

### AUD-001 — Public Read-Only Visitors See Interactive Mutation Controls That Fail With 401
- **Finding ID:** `AUD-001`
- **Severity:** `Medium`
- **Affected files/modules:** `frontend/app/dashboard/page.tsx` (lines 79-97), `frontend/app/exceptions/page.tsx`, `frontend/app/ingestion/page.tsx` (lines 55-73), `frontend/components/dashboard/exception-detail-panel.tsx`
- **Evidence:** In `frontend/app/dashboard/page.tsx`, the "Run Reconciliation" button invokes `reconciliationApi.run()` without checking whether an operator key is configured; when unauthenticated, it catches the `401` and displays `authNotice`. On `frontend/app/ingestion/page.tsx`, `handleUpload` attempts `POST /api/v1/ingestion/upload` and displays the raw error in `uploadError`.
- **Business impact:** Public stakeholders or unauthenticated viewers clicking "Run Reconciliation", "Upload Source File", or exception lifecycle transitions experience failed `401` network requests, which can look like a broken button rather than intentional RBAC protection.
- **Technical impact:** Unnecessary `401` preflight/POST traffic hits serverless functions and pollutes browser network tabs with failed requests.
- **Recommended correction:** Expose a lightweight `GET /api/v1/auth/mode` or UI read-only indicator banner on mutation controls, visually badge operator-only actions with a lock/read-only state when no operator session is active, and provide a clean operator sign-in drawer if interactive mutations are enabled.
- **Dependencies:** Backend auth/session model decision (API key vs. operator session cookie).
- **Estimated implementation effort:** `1-2 days`
- **Acceptance criteria:** Unauthenticated visitors see a clear "Read-Only Mode" indicator on mutation controls with zero unexpected `401` console/network errors during normal exploration; authenticated operators can trigger mutations cleanly.

### AUD-002 — Legacy Empty Placeholder Directories and Duplicate Handover Document
- **Finding ID:** `AUD-002`
- **Severity:** `Low`
- **Affected files/modules:** Root `src/`, `dashboard/`, `database/`, `tests/`, `requirements.txt` (0 bytes), and duplicate `CUSTOMER_HANDOVER.md` vs `docs/CUSTOMER_HANDOVER.md`; `git status -s` showing modified `.gitignore` and `frontend/tsconfig.tsbuildinfo`.
- **Evidence:** Directory listing confirms `src/` (with empty `diagnostics/`, `ingestion/`, `reconciliation/`), `dashboard/`, `database/`, `tests/`, and 0-byte `requirements.txt` exist at repo root alongside the real `backend/` and `frontend/` apps. `CUSTOMER_HANDOVER.md` exists both at root and under `docs/`.
- **Business impact:** Confuses onboarding engineers and technical reviewers inspecting the repository structure.
- **Technical impact:** Risk of editing the wrong `CUSTOMER_HANDOVER.md` or confusing root `tests/`/`requirements.txt` with `backend/tests/` and `backend/requirements.txt`.
- **Recommended correction:** Remove empty legacy placeholder directories (`src/`, `dashboard/`, `database/`, `tests/`, 0-byte `requirements.txt`), consolidate `CUSTOMER_HANDOVER.md` to one canonical location (`docs/CUSTOMER_HANDOVER.md` or root with a pointer), and add `tsconfig.tsbuildinfo` to `.gitignore`.
- **Dependencies:** None.
- **Estimated implementation effort:** `0.5 days`
- **Acceptance criteria:** `git status` is clean, zero 0-byte placeholder files or empty legacy directories remain, and only one canonical `CUSTOMER_HANDOVER.md` exists.

### AUD-003 — Frontend ESLint (`next lint`) Unconfigured & No GitHub Actions CI Workflow
- **Finding ID:** `AUD-003`
- **Severity:** `High`
- **Affected files/modules:** `frontend/package.json` (`"lint": "next lint"`), missing `.eslintrc*` / `eslint.config.*`, missing `.github/workflows/`.
- **Evidence:** Running `cd frontend && npm run lint` hangs prompting `? How would you like to configure ESLint?`. `ls .github/workflows` returned `No such file or directory`.
- **Business impact:** Regressions, type errors, or security issues can be pushed directly to `main` without automated PR checks.
- **Technical impact:** `npm run lint` cannot run non-interactively in CI pipelines.
- **Recommended correction:** Configure ESLint non-interactively (`eslint.config.mjs` or `.eslintrc.json` with `next/core-web-vitals` + `next/typescript`) and add `.github/workflows/ci.yml` running `pytest`, `tsc --noEmit`, `npm run lint`, `vitest run`, and `next build`.
- **Dependencies:** None.
- **Estimated implementation effort:** `0.5-1 day`
- **Acceptance criteria:** `npm run lint` exits `0` non-interactively; GitHub Actions CI runs on every PR and push to `main`.

### AUD-004 — Single-Tenant Data Model Lacks `tenant_id` / Multi-Organization Isolation
- **Finding ID:** `AUD-004`
- **Severity:** `Medium`
- **Affected files/modules:** `backend/app/models/logistics.py`, `backend/app/models/ingestion.py`, `backend/app/models/reconciliation.py`, `backend/app/models/policy.py`, `backend/app/reconciliation/engine.py`
- **Evidence:** All canonical tables (`orders`, `tracking_events`, `invoices`, `carrier_policies`, `exceptions`, `financial_impacts`) and reconciliation queries (`select(Order)`) operate globally without a `tenant_id` or `organization_id` discriminator.
- **Business impact:** Prevents onboarding multiple enterprise logistics customers onto a single shared SWIFTSHIP SaaS deployment.
- **Technical impact:** Requires schema migration, composite unique constraints (`(tenant_id, source_order_id)`), and query-level tenant scoping before multi-customer production use.
- **Recommended correction:** Introduce `organizations`/`tenants` table and `tenant_id` foreign keys with PostgreSQL RLS policies when transitioning from single-customer deployment to multi-tenant SaaS.
- **Dependencies:** Authentication/identity provider integration (Phase 2+ roadmap).
- **Estimated implementation effort:** `5-8 days`
- **Acceptance criteria:** Cross-tenant queries are impossible at both SQLAlchemy and PostgreSQL RLS layers; existing single-tenant test suite passes under default tenant context.

### AUD-005 — Static `carrier_policies` and `fx_rates` Without Effective Date-Range Versioning
- **Finding ID:** `AUD-005`
- **Severity:** `Medium`
- **Affected files/modules:** `backend/app/models/policy.py`, `backend/app/ingestion/currency.py`, `backend/app/reconciliation/engine.py` (lines 58-61)
- **Evidence:** `run_reconciliation()` loads `CarrierPolicy` keyed only by `(p.carrier_code, p.customer_tier)`, overwriting any historical rate versions, and `carrier_policies` are marked `is_illustrative_demo=True`. FX lookup selects the latest `effective_date` rather than matching the invoice's `invoice_date`.
- **Business impact:** Historical contract rate changes or mid-month carrier tariff updates cannot be reconciled accurately across different shipment dates.
- **Technical impact:** Re-running reconciliation after a rate change would retroactively alter exposure for older orders unless policies carry `effective_from`/`effective_to`.
- **Recommended correction:** Add `effective_from` / `effective_to` range columns to `carrier_policies` and match `fx_rates` by `effective_date <= invoice_date` ordered descending.
- **Dependencies:** Alembic migration.
- **Estimated implementation effort:** `2-3 days`
- **Acceptance criteria:** Invoices and orders resolve against the policy and FX rate effective on their transaction date, and policy updates do not mutate historical exposure.
