# SWIFTSHIP — Security Review

**Audit Date:** 2026-12-31  
**Target:** `https://swiftship-fde-challenge.vercel.app` & `main` @ `fd1ab19`

---

## 1. Security Posture Summary

- **Authentication & Fail-Closed Mutations (`backend/app/core/security.py`):** All mutating routes (`POST /reconciliation/run`, `PATCH /reconciliation/exceptions/{id}/status`, `POST /ingestion/upload`, `POST /ingestion/batches`) depend on `require_mutation_access()`. In `production`, missing `ADMIN_API_KEY` fails closed with `503 AUTH_UNCONFIGURED`, and invalid/missing `X-API-Key` returns `401 UNAUTHORIZED` using `hmac.compare_digest`.
- **Secrets & Bundle Hygiene:** No `.env` files are tracked in Git. `ADMIN_API_KEY`, `DATABASE_URL`, `DIRECT_DATABASE_URL`, and `BLOB_READ_WRITE_TOKEN` are never referenced in `frontend/`.
- **Database & Storage:** All 13 Supabase `public` tables have Row-Level Security (RLS) enabled; Vercel Blob store `swiftship-blob` is configured as `private` (`x-vercel-blob-access: private`).
- **SQL Injection & Error Handling:** All queries use SQLAlchemy 2.x parameterized constructs; `backend/app/core/exceptions.py` catches unhandled exceptions and returns sanitized `INTERNAL_SERVER_ERROR` envelopes without stack traces or DB URLs.

---

## 2. Security Findings

### SEC-001 — Frontend Production Dependencies Contain 1 Critical and 3 High Vulnerabilities
- **Finding ID:** `SEC-001`
- **Severity:** `High`
- **Affected files/modules:** `frontend/package.json`, `frontend/package-lock.json` (`next@15.1.6`, `zod@^3.24.1`, transitive `postcss`, `sharp`)
- **Evidence:** `cd frontend && npm audit --omit=dev --json` reported `4` vulnerabilities (`1` critical, `3` high):
  - `next`: `critical` (`<=16.3.0-preview.10`)
  - `postcss`: `high` (`<=8.5.22`, via `next`)
  - `sharp`: `high` (`<=0.35.5-rc.1`, via `next`)
  - `zod`: `high` (`<4.6.6`)
- **Business impact:** Exposes the public Next.js frontend to known framework and validation CVEs until patched.
- **Technical impact:** Outdated `next` (15.1.6) and `zod` (3.24.x) carry disclosed security advisories.
- **Recommended correction:** Upgrade `next` to the latest patched Next.js 15.x/16.x release and upgrade `zod` to `>=4.6.6` (or patched 3.x/4.x compatible with `@hookform/resolvers`), then re-run `npm run typecheck`, `vitest`, `next build`, and Playwright E2E.
- **Dependencies:** `@hookform/resolvers` compatibility check if upgrading `zod` to v4.
- **Estimated implementation effort:** `1 day`
- **Acceptance criteria:** `npm audit --omit=dev` reports `0` critical and `0` high vulnerabilities, and all frontend tests + build pass.

### SEC-002 — In-Memory Rate Limiter Is Per-Instance and Keys on `request.client.host`
- **Finding ID:** `SEC-002`
- **Severity:** `Medium`
- **Affected files/modules:** `backend/app/core/security.py` (lines 12-54)
- **Evidence:** `_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)` stores timestamps in local Python process memory and reads `request.client.host` (`client_ip = request.client.host if request.client else "unknown"`).
- **Business impact:** On Vercel serverless functions, cold starts and concurrent instances do not share `_RATE_BUCKETS`, and behind Vercel's edge proxy `request.client.host` may represent the proxy IP rather than the caller IP, allowing rate limits to be bypassed or shared across clients.
- **Technical impact:** Brute-force or spam attempts against `X-API-Key` or `/api/v1/ingestion/upload` are only throttled per warm container.
- **Recommended correction:** Extract the client IP from `x-forwarded-for` (first untrusted hop) when running behind Vercel (`settings.is_vercel`), and optionally back rate limiting with Vercel WAF Rate Limiting rules or a lightweight PostgreSQL token-bucket table if strict global enforcement is needed.
- **Dependencies:** Vercel WAF / proxy header verification.
- **Estimated implementation effort:** `1-2 days`
- **Acceptance criteria:** Rate limiting enforces per-client-IP limits accurately behind Vercel's reverse proxy, and brute-force bursts are blocked consistently.

### SEC-003 — Single Shared `ADMIN_API_KEY` Without User Attribution or Role Separation
- **Finding ID:** `SEC-003`
- **Severity:** `Medium`
- **Affected files/modules:** `backend/app/core/security.py`, `backend/app/models/reconciliation.py` (`AuditLog.actor`)
- **Evidence:** All authenticated mutations share a single static `ADMIN_API_KEY` header (`X-API-Key`) with no user identity, role claims (e.g., `ops_analyst` vs `finance_approver` vs `admin`), or key rotation overlap window.
- **Business impact:** Audit logs cannot distinguish which individual operator transitioned an exception status or uploaded a batch, and key rotation requires immediate cutover.
- **Technical impact:** `AuditLog.actor` relies on client-supplied `actor` strings in status updates rather than cryptographically verified identity.
- **Recommended correction:** Introduce scoped operator tokens / OIDC or JWT-based user authentication (e.g., Supabase Auth / Clerk / Better Auth) with RBAC roles (`viewer`, `operator`, `admin`) and server-derived `actor` in `AuditLog`.
- **Dependencies:** Identity provider integration.
- **Estimated implementation effort:** `3-5 days`
- **Acceptance criteria:** Every mutating API call records a verified user ID in `AuditLog.actor`, and read-only users cannot invoke mutations.

### SEC-004 — `CORS_ORIGINS` Defaults to Localhost and Relies on Manual Env Configuration
- **Finding ID:** `SEC-004`
- **Severity:** `Low`
- **Affected files/modules:** `backend/app/core/config.py` (lines 31-34, 90-120)
- **Evidence:** `cors_origins` defaults to `"http://localhost:3000,http://127.0.0.1:3000"`. While `validate_startup()` checks production configuration, any misconfigured preview domain must be explicitly listed.
- **Business impact:** Preview deployments on dynamic `*.vercel.app` URLs can face CORS blocks unless explicitly configured, while overly broad regexes could expose APIs.
- **Technical impact:** Same-origin Vercel rewrites (`/api/:path*` -> `backend`) avoid browser CORS for first-party requests, but cross-origin callers require exact `CORS_ORIGINS`.
- **Recommended correction:** Keep strict origin allowlist in production (`https://swiftship-fde-challenge.vercel.app`) and document preview-origin handling explicitly in `docs/SUPABASE_SETUP.md` / deployment docs.
- **Dependencies:** None.
- **Estimated implementation effort:** `0.5 days`
- **Acceptance criteria:** Startup validation rejects wildcard `*` in `production` and logs active allowed origins cleanly without secrets.
