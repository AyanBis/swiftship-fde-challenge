# SWIFTSHIP — Release 1 Independent Audit Report

**Audit Date:** 2026-12-31  
**Branch Audited:** `feat/release-1-security-foundation`  
**HEAD Commit SHA:** `1d4cdc9301cfc06050f6b11233abe165e726d50b`  
**Starting Commit (`main`):** `fd1ab19` (`36` files changed, `+6632 / -912`)  
**Production Target (Read-Only):** `https://swiftship-fde-challenge.vercel.app` (serving `main` @ `f231f45`)  
**Decision:** **C. NOT APPROVED** (2 unresolved `P1 — High` merge blockers)

---

## 1. Executive Summary

Release 1 (`feat/release-1-security-foundation`) delivers meaningful security and engineering improvements: backend dependencies are clean under `pip-audit` (`0` vulnerabilities), frontend critical CVEs are patched (`next@15.5.31`, `zod@4.6.7`), non-interactive ESLint 9 is configured (`0` errors/warnings), PostgreSQL-backed rate limiting (`rate_limit_buckets`) is implemented with atomic SQL upserts, and public read-only vs. operator UX separation prevents unauthenticated visitors from triggering `401` errors on UI exploration.

However, **independent verification disproved two key Release 1 claims**:
1. **GitHub Actions CI is currently FAILING (`P1-01`):** Run `52836097077` failed in `Backend (Pytest, Migrations, Pip-Audit)` with **`19 failed, 36 passed`** because `.github/workflows/ci.yml` sets `ADMIN_API_KEY: ci-test-admin-key` globally, causing 19 existing integration tests to receive `401 Unauthorized`.
2. **Frontend Lockfile Inconsistency (`P1-02`):** `npm ci --dry-run` fails with `Missing: picomatch@2.3.2 from lock file`, and `zod@4.6.7` conflicts with `@hookform/resolvers@^3.9.1` (`3.10.0`) unless `--legacy-peer-deps` is passed.

Additionally, red-team testing identified `P2` hardening gaps in the rate limiter (fixed-window boundary burst allowing `20` requests in `2s`, attacker-spoofable `X-Forwarded-For` `parts[0]` when `TRUST_PROXY_HEADERS=true`, unbounded `rate_limit_buckets` row growth, and fail-open memory fallback across serverless instances).

---

## 2. Audit Scope & Methodology

- **Git & Changeset:** Verified branch, exact SHA `1d4cdc9301cfc06050f6b11233abe165e726d50b`, clean working tree, and `git diff --stat fd1ab19..HEAD`.
- **CI Inspection:** Executed `gh run list` and `gh run view 52836097077 --log` against actual GitHub Actions execution.
- **Dependencies:** Ran `npm audit`, `npm audit --omit=dev`, `npm ls --depth=0`, `npm ci --dry-run`, `pip check`, and `pip-audit -r backend/requirements.txt`.
- **Database & Migrations:** Tested `alembic upgrade head`, `downgrade 32f984b4cea4`, and re-upgrade on a fresh isolated database (`swiftship_audit_tmp`).
- **Rate Limiting Red-Team:** Tested all 15 scenarios (threshold, boundary burst, concurrency, IPv4/IPv6, missing client, spoofed `X-Forwarded-For`, DB failure/fallback, stale rows, overhead).
- **Regressions & Production:** Ran backend `pytest` twice (`55 passed` locally when `ADMIN_API_KEY` is unset), `validate_email_grounding.py`, frontend `lint`/`typecheck`/`vitest`/`next build`, Playwright E2E, and read-only GET probes against `https://swiftship-fde-challenge.vercel.app`.

---

## 3. Summary of Findings by Severity

| ID | Severity | Area | Summary |
|---|---|---|---|
| `P1-01` | `P1 — High` | CI/CD | GitHub Actions CI run `52836097077` fails (`19 failed, 36 passed`) due to `ADMIN_API_KEY` in `.github/workflows/ci.yml` |
| `P1-02` | `P1 — High` | Dependencies | `npm ci` without `--legacy-peer-deps` fails (`Missing: picomatch@2.3.2` + `zod@4.6.7` / `@hookform/resolvers@3.10.0` peer conflict) |
| `P2-01` | `P2 — Medium` | Rate Limiting | Fixed-window boundary burst allows `2x` limit (`20` requests in `2s`) |
| `P2-02` | `P2 — Medium` | Rate Limiting | `resolve_client_ip` reads `parts[0]` of `X-Forwarded-For`, spoofable behind proxies that append client IP |
| `P2-03` | `P2 — Medium` | Rate Limiting | Fail-open fallback to per-instance `_RATE_BUCKETS` permits distributed bypass during DB outage or pre-migration |
| `P2-04` | `P2 — Medium` | Rate Limiting / DB | `rate_limit_buckets` has no TTL/cleanup, causing unbounded table growth |
| `P2-05` | `P2 — Medium` | Auth / Audit | Shared `ADMIN_API_KEY` lacks per-operator identity in `AuditLog.actor` |
| `P2-06` | `P2 — Medium` | Dependencies | Remaining `postcss <=8.5.22` (high) and `next` (moderate) advisories; dev-only `vitest`/`vite` criticals |
| `P2-07` | `P2 — Medium` | CI/CD | `.github/workflows/ci.yml` lacks `permissions:`, `concurrency:`, `timeout-minutes:`, SHA-pinned actions, and `validate_email_grounding.py` |
| `P3-01` | `P3 — Low` | Rate Limiting | `request.client=None` collapses all missing-client requests into one `"unknown"` bucket; extra `NullPool` DB connection per mutation |

Detailed evidence and reproduction steps are recorded in [RELEASE_1_SECURITY_FINDINGS.md](file:///Users/ayanbiswas/Desktop/ANTBOX_FDE_CHALLENGE/docs/RELEASE_1_SECURITY_FINDINGS.md), test logs in [RELEASE_1_TEST_EVIDENCE.md](file:///Users/ayanbiswas/Desktop/ANTBOX_FDE_CHALLENGE/docs/RELEASE_1_TEST_EVIDENCE.md), and fixes in [RELEASE_1_REMEDIATION_PLAN.md](file:///Users/ayanbiswas/Desktop/ANTBOX_FDE_CHALLENGE/docs/RELEASE_1_REMEDIATION_PLAN.md).

---

## 4. Production Verification & Original Assignment Baseline

- **Live Production (`https://swiftship-fde-challenge.vercel.app`, read-only):**
  - `/api/health`: `200` (`3.15s`), `/api/health/db`: `200` (`1.98s`), `/api/v1/reconciliation/runs`: `200` (`1.36s`), `/api/v1/reconciliation/summary`: `200` (`2.03s`), `/api/v1/diagnostics/control-tower`: `200` (`1.58s`), `/dashboard`: `200` (`0.66s`).
- **Original Assignment Baseline (Verified Locally & on Live Production):**
  - `48` exceptions, `$1,196.8080` identified exposure, `$511.8080` historical disputed billing / potential AP recovery, `$685.0000` SLA penalty exposure, `10` non-financial operational risks, `monthly_projection_supported: False`.
  - Email grounding (`scripts/validate_email_grounding.py`): **`GROUNDING PASSED`**.

---

## 5. Explicit Release Recommendation

**C. NOT APPROVED FOR MERGE**

Merge to `main` is blocked by `P1-01` (failing GitHub Actions backend CI) and `P1-02` (broken `npm ci` lockfile / peer dependency conflict). Once `P1-01` and `P1-02` are fixed and CI is green on GitHub, the branch can be re-evaluated for approval.
