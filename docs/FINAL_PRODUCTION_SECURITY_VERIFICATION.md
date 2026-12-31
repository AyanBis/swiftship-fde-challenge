# SWIFTSHIP — Final Production Security Verification

**Date:** 2026-12-31  
**Production URL:** `https://swiftship-fde-challenge.vercel.app`  
**Audited `main` Commit:** `d1767ef1e57afcc1ee0bc5b34d2a0d3f5acb1e6d`

---

## 1. Security Control Matrix

| Control | Evidence | Classification |
|---|---|---|
| **Public Read-Only Access** | `GET /api/v1/reconciliation/summary` (`200`), `GET /api/v1/reconciliation/audit-logs` (`200`), `GET /api/health/db` (`200`) | `PASS` |
| **Missing / Invalid Operator Key** | `POST /api/v1/reconciliation/run` with no key and with `X-API-Key: invalid-audit-key` both returned `401` with `NO_LEAK: True` | `PASS` |
| **Authorized Operator Mutation (Live Prod)** | Plaintext `ADMIN_API_KEY` is stored as a `Hidden` Vercel `Secret` (not exposed via `vercel env pull`); not executed without plaintext secret | `NOT VERIFIED` |
| **Rate-Limit Configuration** | Inspected `backend/app/core/security.py`: `RATE_LIMIT_WINDOW_SECONDS = 60`, `RATE_LIMIT_MAX_RECONCILE = 10`, `RATE_LIMIT_MAX_INGESTION = 30`, `RATE_LIMIT_MAX_MUTATIONS = 60`; `enforce_rate_limit` runs after `ADMIN_API_KEY` check | `PASS` |
| **Live Production `429` & `Retry-After`** | Requires valid `ADMIN_API_KEY` to pass `require_mutation_access` before `enforce_rate_limit` executes | `NOT VERIFIED` |
| **Fail-Closed DB Rate Limiting (Isolated)** | `pytest tests/test_rate_limiting.py tests/test_security_and_storage.py` (`14 passed`): verifies `429`, `Retry-After`, concurrent buckets, proxy header parsing, and fail-closed `503` on DB outage | `PASS` |
| **CORS, SQLi, Upload Limits & Blob Privacy** | Untrusted `Origin: https://evil.example.com` denied; SQLi search `?q='; DROP TABLE orders; --` parameterized (`200`, `total=0`); `> 4 MB` upload rejected (`413`); `.env` gitignored | `PASS` |
| **Dependency Advisories** | `pip check` clean; `npm audit --omit=dev` has only `next@15.5.31` / bundled build-time `postcss@8.4.31` (`GHSA-qx2v-qp2m-jg93`, `GHSA-6g55-p6wh-862q`, `GHSA-fxqj-rqcc-2cmp`, `GHSA-r28c-9q8g-f849`) | `ACCEPTED RISK` |
