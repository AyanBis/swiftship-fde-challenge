# SWIFTSHIP — Release 1.1 Final Acceptance Report

**Audit Date:** 2026-12-31  
**Branch Audited:** `fix/release-1-audit-remediation`  
**HEAD Commit SHA:** `807a30a0798647b9ad580494f69a9f4a37298fc1`  
**GitHub Actions Run:** `52902168133` (`https://github.com/AyanBis/swiftship-fde-challenge/actions/runs/52902168133`)  
**Decision:** **APPROVED FOR MERGE** (`0` unresolved P0/P1 issues)

---

## A. Git & CI Verification

- **Branch & HEAD:** Confirmed `fix/release-1-audit-remediation` at exact SHA `807a30a0798647b9ad580494f69a9f4a37298fc1`, with clean working tree prior to writing this report.
- **GitHub Actions Run `52902168133`:** `status: completed`, `conclusion: success`, `headSha: 807a30a0798647b9ad580494f69a9f4a37298fc1`.
  - **Backend job (`Backend (Pytest, Migrations, Grounding, Pip-Audit)`):** All steps succeeded (`pip check`, `pip-audit`, `alembic upgrade head`, `pytest`, `validate_email_grounding.py` against `postgres:16-alpine`).
  - **Frontend job (`Frontend (Lint, Typecheck, Vitest, Build, Audit)`):** All steps succeeded (`npm ci`, `eslint .`, `tsc --noEmit`, `vitest run`, `next build`, `npm audit --omit=dev --audit-level=critical`).
  - Zero skipped test/security jobs; zero production secrets in workflow.

---

## B. Dependency Audit Discrepancy Analysis

- **Backend:** `pip check` reported `No broken requirements found`; `pip-audit -r backend/requirements.txt` reported `No known vulnerabilities found`.
- **Frontend (`npm audit --omit=dev` vs `npm audit`):**
  - `npm audit --omit=dev` reports **2 production vulnerabilities** (`0` critical, `1` high, `1` moderate).
  - Full `npm audit` reports **4 total vulnerabilities** (`0` critical, `3` high, `1` moderate).
  - **The difference (`2` additional high-severity dev advisories)** is `parse5` and its parent `jsdom` (used only by Vitest in dev/test environments):

| Package | Installed Range | Severity | Scope | Advisory ID(s) | Dependency Path | Fixed Version & Compatibility | Recommended Action |
|---|---|---|---|---|---|---|---|
| `postcss` | `<=8.5.22` | `high` | Production (`build-time` CSS) | `GHSA-6g55-p6wh-862q` (high), `GHSA-r28c-9q8g-f849` (high), `GHSA-qx2v-qp2m-jg93` (mod), `GHSA-fxqj-rqcc-2cmp` (mod) | `next` -> `postcss` | `next@16.5.3` (`isSemVerMajor: true`) | Defer to planned Next 16 compatibility spike; SWIFTSHIP compiles static first-party CSS only. |
| `next` | `9.3.4-canary.0 - 16.3.0-preview.10` | `moderate` | Production | Rollup `via: postcss` | `next` | `next@16.5.3` (`isSemVerMajor: true`) | Same as above (`P2-06`). |
| `parse5` | `>=7.0.0 <8.1.1` | `high` | Dev-only (`Vitest`) | `GHSA-wp8c-jm64-5g84` (DoS via low-surrogate pairing) | `jsdom` -> `parse5` | `jsdom@29.1.1` (`isSemVerMajor: true`) | Upgrade `jsdom` in a follow-up dev-tooling PR; never exposed in production runtime/bundle. |
| `jsdom` | `20.0.0 - 27.0.0` (`25.0.1`) | `high` | Dev-only (`Vitest`) | Rollup `via: parse5` | `jsdom` | `jsdom@29.1.1` (`isSemVerMajor: true`) | Same as above (`P2-08`). |

---

## C. Sliding-Window Rate Limiter Correctness

- **SQL & Transaction Semantics (`backend/app/core/security.py`):**
  1. `INSERT INTO rate_limit_buckets (...) ON CONFLICT (bucket_key) DO NOTHING` (`_SEED_BUCKET_SQL`) guarantees concurrent first-request initialization never raises `UniqueViolation`.
  2. `SELECT ... FROM rate_limit_buckets WHERE bucket_key = :bucket_key FOR UPDATE` (`_LOCK_BUCKET_SQL`) acquires an exclusive PostgreSQL row lock inside `with engine.begin() as conn:`, serializing concurrent requests across independent app instances.
  3. Weighted sliding count `effective_count = new_curr_cnt + new_prev_cnt * ((60 - elapsed_in_curr) / 60)` is evaluated **before** incrementing `request_count`, so rejected `429` bursts do not inflate the counter and return an accurate `Retry-After` header.
- **Adversarial Verification (`swiftship_gate_tmp`):**
  - **Simultaneous first-request race (2 independent `create_app()` instances, 16 concurrent threads, empty table):** `200=10, 429=6`, `Retry-After` headers `['32', '32', '31']`.
  - **Concurrent boundary burst (`10` at `t=59s`, then `6` concurrent at `t=61s`):** `[429, 429, 429, 429, 429, 429]` (`0` bypassed).
  - **Cleanup race (`prune_expired_buckets`):** `deleted_expired=1, active_preserved=1`.

---

## D. Proxy Trust & Client Identity

- `resolve_client_ip()` validates every candidate via `ipaddress.ip_address()` (supporting IPv4 & IPv6, rejecting malformed strings such as `<script>`).
- When `is_vercel=True`, only `X-Vercel-Forwarded-For` and `X-Real-IP` are inspected (set at Vercel Edge).
- When `TRUST_PROXY_HEADERS=true` outside Vercel, `X-Forwarded-For` is parsed from the **right** (`reversed`), preventing left-most spoofing.
- Otherwise, all forwarded headers are ignored and `request.client.host` is used (falling back to `"unknown"` if `request.client` is `None`).

---

## E. Fail-Closed Behaviour

- In `production`, any `SQLAlchemyError` (`OperationalError`, timeout, or missing `rate_limit_buckets` `ProgrammingError`) raises `503 RATE_LIMIT_UNAVAILABLE` on mutating endpoints—preventing silent fallback to ineffective per-instance memory counters—while public read endpoints (`GET /api/health`, `/dashboard`, `/summary`) remain `200 OK`.

---

## F. Operator Attribution Limitation

- `GET /api/v1/auth/status` returns `actor: "operator:<8-char-sha256>"` when `X-API-Key` matches `ADMIN_API_KEY` (and `actor: null` in `public_viewer` mode), never exposing the secret.
- **Limitation (`P2-05`):** Because `ADMIN_API_KEY` is a single shared secret, `operator:<hash>` identifies **possession of the shared operator key**, not an individual human operator. True multi-operator accountability requires per-user authentication (e.g., JWT/OIDC) in a future release.

---

## G. Migration Verification (`swiftship_gate_tmp`)

- Inspected `a1b2c3d4e5f6_release1_rate_limit_buckets.py` and `b2c3d4e5f6a7_release1_1_sliding_window_and_cleanup.py`.
- Upgraded fresh empty DB from base (`ff31dad23d37` -> `82114175e8b5` -> `32f984b4cea4` -> `a1b2c3d4e5f6` -> `b2c3d4e5f6a7`).
- Verified columns (`bucket_key`, `window_start`, `request_count`, `prev_window_start`, `prev_count`), PK (`pk_rate_limit_buckets`), and index (`idx_rate_limit_buckets_window_start`).
- Verified downgrade (`b2c3d4e5f6a7 -> a1b2c3d4e5f6 -> 32f984b4cea4`) and re-upgrade to `head`.

---

## H. Regression & Assignment Baseline

- **Backend `pytest` (twice):** `56 passed, 3 warnings` on both runs.
- **Assignment Financial Baseline (`2026-12-10T00:00:00Z`):** `48` exceptions, `$1,196.8080` USD identified exposure, `$511.8080` historical disputed billing / AP recovery, `$685.0000` illustrative SLA penalty exposure, `10` non-financial operational risks.
- **Email Grounding:** `GROUNDING PASSED`.
- **Frontend:** `npm ci` clean, `eslint .` (`0` errors), `tsc --noEmit` (`0` errors), `vitest` (`2` files, `4 passed`), `next build` (`12/12` routes), Playwright E2E (`7 passed`).

---

## I. Remaining Findings & Final Decision

- **P0 / P1:** `0`
- **P2 (Residual):** `P2-05` (shared `ADMIN_API_KEY` lacks individual human identity), `P2-06` (`postcss`/`next` requires Next 16 major upgrade), `P2-08` (`jsdom`/`parse5` dev-only high advisory requires `jsdom@29` major upgrade).
- **P3 (Residual):** `P3-01` (missing `request.client` collapses to `"unknown"`; separate `NullPool` connection per mutation rate check).

**Final Decision: APPROVED FOR MERGE**
- Note for controlled production deployment: apply Alembic migrations `a1b2c3d4e5f6` and `b2c3d4e5f6a7` to Supabase PostgreSQL before enabling Release 1.1 in production so `rate_limit_buckets` exists for fail-closed mutation enforcement.
