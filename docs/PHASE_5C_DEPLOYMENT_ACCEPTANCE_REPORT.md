# SWIFTSHIP — Phase 5C Deployment & Acceptance Report

**Date:** 2026-12-30  
**Target GitHub Repository:** `https://github.com/AyanBis/swiftship-fde-challenge`  
**Branch:** `main`

---

## 1. Summary Status Matrix

| Area | Status | Notes |
| :--- | :---: | :--- |
| **GitHub Publication** | **PASS** | Public repository `AyanBis/swiftship-fde-challenge` created and pushed on `main` |
| **Backend Regression Suite (`pytest`)** | **PASS** | 38 passed, 0 failed (including fail-closed `ADMIN_API_KEY`, CORS, 4 MB upload limit, Blob storage) |
| **Frontend Build & Checks** | **PASS** | `tsc --noEmit` (0 errors), `vitest run` (2 passed), `next build` (12 routes) |
| **Supabase Live Database & RLS** | **PASS** | `SELECT 1`, `alembic_version = 32f984b4cea4`, all 12 table counts, RLS enabled on all 13 `public` tables, backend role `postgres` |
| **Supabase Reconciliation Baseline** | **PASS** | Run `4f32996e-4392-4fc2-a005-fdc7a1a0fb4b` (`48` exceptions, `$1,196.8080 USD` exposure, zero ledger discrepancies) |
| **Vercel Deployment** | **BLOCKED** | Vercel CLI not installed locally; requires Vercel Dashboard import & env var configuration |
| **Vercel Blob Live Upload** | **NOT TESTED** | `VercelBlobStorage` implemented & unit-tested; `BLOB_READ_WRITE_TOKEN` not yet provisioned |
| **Public URL Frontend & API Smoke Tests** | **NOT TESTED** | Pending Vercel deployment |

---

## 2. Security & Upload Hardening Applied in Phase 5C

1. **Fail-Closed Production Authentication**:
   - `backend/app/core/config.py`: `validate_startup()` blocks startup if `APP_ENV=production` and `ADMIN_API_KEY` is missing, or if `CORS_ORIGINS` contains `*`.
   - `backend/app/core/security.py`: `require_mutation_access()` fails closed (`503 AUTH_UNCONFIGURED`) in production if `ADMIN_API_KEY` is unset, and rejects missing/invalid `X-API-Key` (`401 UNAUTHORIZED`) on all mutating `POST`/`PATCH` endpoints.
   - `ADMIN_API_KEY` is never exposed to frontend code or browser bundles.
2. **Vercel 4.5 MB Request Body Limit**:
   - `backend/app/ingestion/parser.py`: Reduced `MAX_UPLOAD_BYTES` from `10 MB` to `4 MB` (`4 * 1024 * 1024` bytes), safely below Vercel Serverless Functions' 4.5 MB request body limit.
3. **Supabase Row Level Security (RLS)**:
   - Verified `rowsecurity = True` on all 13 `public` tables (`alembic_version` + 12 application tables) and verified backend connects as `postgres` role. Unauthenticated PostgREST `anon` access is blocked without breaking backend operations.

---

## 3. Exact Manual Steps Remaining for Vercel Deployment

1. **Create Vercel Blob Store**:
   - In Vercel Dashboard → **Storage** → **Create Database / Store** → **Blob** → link to your SWIFTSHIP project (`BLOB_READ_WRITE_TOKEN` is auto-injected).
2. **Import GitHub Project**:
   - Import `https://github.com/AyanBis/swiftship-fde-challenge` in Vercel Dashboard (Root Directory: `.` — uses `vercel.json` Vercel Services configuration).
3. **Configure Production Environment Variables** (Production only — do not copy production credentials to Preview):
   - `DATABASE_URL` = Supabase Transaction Pooler URL (`port 6543`, `sslmode=require`)
   - `DIRECT_DATABASE_URL` = Supabase Direct URL (`port 5432`, `sslmode=require`)
   - `DB_POOL_MODE` = `serverless`
   - `APP_ENV` = `production`
   - `ADMIN_API_KEY` = securely generated random secret (e.g. `openssl rand -hex 32`)
   - `CORS_ORIGINS` = `https://<your-vercel-domain>`
   - `BLOB_READ_WRITE_TOKEN` = (auto-linked from Vercel Blob store)
4. **Deploy & Verify Public Endpoints**:
   - Verify `GET https://<your-vercel-domain>/api/health` → `200 OK`
   - Verify `GET https://<your-vercel-domain>/api/health/db` → `200 OK` (`connected`)
   - Verify `GET https://<your-vercel-domain>/api/v1/reconciliation/summary` → `$1,196.8080`
   - Verify unauthenticated `POST /api/v1/reconciliation/run` → `401 UNAUTHORIZED`
   - Verify authorized `POST /api/v1/ingestion/upload` with `X-API-Key` → persists to Vercel Blob (`provider: "vercel_blob"`).
