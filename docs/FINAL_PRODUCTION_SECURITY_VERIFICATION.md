# SWIFTSHIP — Final Production Security Verification & 401 Root-Cause Investigation

**Verification Timestamp:** `2026-12-31T14:58:59.932493+00:00`  
**Production URL:** `https://swiftship-fde-challenge.vercel.app`  
**Production Deployment ID:** `dpl_AKKeK2atqnBCTB8FyKnYnMoXoYiA` (`Ready`, `created 2026-12-31 20:22:36 IST`)  
**Audited `main` Commit:** `36c229313d885c95922e254ff5c1c35033b4fcf7`

---

## 1. Security Control Matrix

| Control | Evidence | Classification |
|---|---|---|
| **Deployment & Health** | `dpl_AKKeK2atqnBCTB8FyKnYnMoXoYiA` (`Ready`, assigned to `swiftship-fde-challenge.vercel.app`); `/api/health` (`200`, `environment: production`), `/api/health/db` (`200`, `database: connected`) | `PASS` |
| **Public Read-Only Access** | `GET /api/v1/reconciliation/summary` (`200`), `GET /api/v1/reconciliation/audit-logs` (`200`), `GET /api/health/db` (`200`) | `PASS` |
| **Missing / Invalid Operator Key** | Unauthenticated and mismatched `X-API-Key` mutating requests returned `401 UNAUTHORIZED` with `NO_LEAK: True` | `PASS` |
| **Authorized Operator Mutation (Live Prod)** | `PATCH /api/v1/reconciliation/exceptions/0578daec-fa67-4016-a18b-5d6fa7aef37a/status` (`OPEN` → `INVESTIGATING`) returned HTTP `200`, `status: "INVESTIGATING"` | `PASS` |
| **State-Machine Enforcement (Live Prod)** | Attempted backward restore `INVESTIGATING` → `OPEN` was cleanly rejected with HTTP `400 INVALID_STATE_TRANSITION` (`"Invalid exception transition from 'INVESTIGATING' to 'OPEN'."`); exception remains validly in `INVESTIGATING` | `PASS` |
| **Live Audit Record** | `GET /api/v1/reconciliation/audit-logs?limit=2` returned HTTP `200` with `EXCEPTION_STATUS_TRANSITION` for `0578daec-fa67-4016-a18b-5d6fa7aef37a` (`{'status': 'INVESTIGATING'}`, actor `operator`) | `PASS` |
| **Live Production `429` & `Retry-After`** | `POST /api/v1/ingestion/upload` (`0`-byte `empty.csv`, `ERP_ORDERS`): `30` requests within `RATE_LIMIT_MAX_INGESTION = 30` / `60s` passed auth/rate-limit and failed validation (`400 EMPTY_FILE`, zero DB writes); request `31` returned **`HTTP 429 RATE_LIMIT_EXCEEDED`** with **`Retry-After: 6`** and sanitized JSON body (`{"error":{"code":"RATE_LIMIT_EXCEEDED",...,"details":{"retry_after_seconds":6}}}`) | `PASS` |
| **Production Data Integrity** | Pre: `48` exceptions, `$1,196.8080`, `3` batches, `48 OPEN`, `2` audit logs. Post: `48` exceptions, `$1,196.8080`, `3` batches, `47 OPEN` + `1 INVESTIGATING`, `3` audit logs. Zero unintended records created. | `PASS` |
| **Fail-Closed DB Rate Limiting (Isolated)** | `pytest tests/test_rate_limiting.py tests/test_security_and_storage.py` (`14 passed`): verifies `429`, `Retry-After`, concurrent buckets, proxy parsing, and fail-closed `503` on DB outage | `PASS` |
| **CORS, SQLi, Upload Limits & Blob Privacy** | Untrusted `Origin: https://evil.example.com` denied; SQLi `q` parameterized (`200`, `total=0`); `> 4 MB` upload rejected (`413`); `.env` gitignored | `PASS` |
| **Dependency Advisories** | `pip check` clean; `npm audit --omit=dev` has only `next@15.5.31` / bundled build-time `postcss@8.4.31` | `ACCEPTED RISK` |

---

## 2. Prior 401 Resolution Note
- Prior `401` attempts occurred against `dpl_2oqHRG1EQf1cxkqWdJhf2JeCmkrX` / `dpl_684cLwPTdLPzsvoGDo7BzmnPs22M` before the founder rotated `ADMIN_API_KEY` and redeployed `dpl_AKKeK2atqnBCTB8FyKnYnMoXoYiA`.
- Once rotated and redeployed, all live production operator authentication, audit-logging, and `429` sliding-window rate-limiting checks passed end-to-end with zero credential exposure.
