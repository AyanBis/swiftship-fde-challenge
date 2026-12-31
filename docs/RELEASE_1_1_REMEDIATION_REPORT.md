# SWIFTSHIP — Release 1.1 Remediation Report

**Branch:** `fix/release-1-audit-remediation`  
**Starting Commit (`feat/release-1-security-foundation`):** `1d4cdc9301cfc06050f6b11233abe165e726d50b`  
**Scope:** Audit-driven remediation of `P1-01`, `P1-02`, and `P2-01` through `P2-07`.

---

## 1. Executive Summary

Release 1.1 resolves both `P1` merge blockers and all targeted `P2` security, rate-limiting, dependency, and CI hardening findings from the Release 1 Independent Audit:

1. **`P1-01` (GitHub Actions Backend CI):** Removed global `ADMIN_API_KEY` from `.github/workflows/ci.yml` `backend.env` so integration test fixtures run cleanly while explicit auth tests (`test_security_and_storage.py`, `test_rate_limiting.py`) test `401`, `503`, and `200` via `monkeypatch`. Added `pip check` and `validate_email_grounding.py` to CI.
2. **`P1-02` & `P2-06` (Frontend Lockfile & Dependency Advisories):** Upgraded `@hookform/resolvers` to `^7.1.2` (compatible with `zod@4.6.7`) and `vitest` / `@vitejs/plugin-react` to `^4.1.2` / `^5.0.0`, regenerated `frontend/package-lock.json` without `--legacy-peer-deps`, and verified `npm ci` + `npm ls` pass cleanly. Dev-only critical advisories dropped from `3` to **`0`** (`0` criticals across all dev+prod packages).
3. **`P2-01`..`P2-04` (Rate Limiting):** Replaced fixed-window counters with an atomic PostgreSQL **sliding-window counter** (`rate_limit_buckets` + `Retry-After` header), conservative right-most `X-Forwarded-For` + `ipaddress` validation, **fail-closed `503 RATE_LIMIT_UNAVAILABLE`** in production on store outage, and bounded opportunistic cleanup (`idx_rate_limit_buckets_window_start`).
4. **`P2-05` (Operator Attribution):** Added non-secret key fingerprint (`operator:<8-char-sha256>`) to `/api/v1/auth/status` while documenting single-key non-repudiation limits until per-user auth is introduced.
5. **`P2-07` (CI Hardening):** Added top-level and job-level `permissions: { contents: read }`, `concurrency` cancellation, `timeout-minutes: 15`, SHA-pinned GitHub Actions, and Node `22`.

---

## 2. Final Acceptance Gate Status

- **P0 / P1 Remaining:** `0`
- **Residual P2/P3:**
  - `P2-06 (residual)`: `postcss <=8.5.22` (high, build-time CSS only) and `next` (moderate) require `next@16.x` major upgrade (deferred).
  - `P2-05 (residual)`: Shared `ADMIN_API_KEY` cannot distinguish individual human operators without per-user authentication (planned Release 2/3).
  - `P3-01 (residual)`: Missing `request.client` collapses to `"unknown"`; DB rate-limit check uses its own `NullPool` connection.
- **Recommendation:** **APPROVED FOR MERGE** (once GitHub Actions CI run on `fix/release-1-audit-remediation` completes green).
