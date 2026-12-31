# SWIFTSHIP — Release 1 Independent Test & Benchmark Evidence

**Audit Date:** 2026-12-31  
**Branch / Commit:** `feat/release-1-security-foundation` @ `1d4cdc9301cfc06050f6b11233abe165e726d50b`

---

## 1. Local & CI Test Execution Matrix

| Suite / Check | Environment | Result | Notes |
|---|---|---|---|
| GitHub Actions CI (`52836097077`) — Backend | GitHub `ubuntu-latest` + `postgres:16-alpine` | **FAIL (`19 failed, 36 passed`)** | `ADMIN_API_KEY: ci-test-admin-key` broke 19 unauthenticated test calls (`P1-01`). |
| GitHub Actions CI (`52836097077`) — Frontend | GitHub `ubuntu-latest` + Node 20 | **PASS** | `npm ci --legacy-peer-deps`, `lint`, `typecheck`, `vitest`, `next build`, `npm audit --audit-level=critical`. |
| Backend `pytest -q --tb=short` (Run 1) | Local `swiftship_test` (`ADMIN_API_KEY` unset) | **PASS (`55 passed, 3 warnings` in `5.75s`)** | 50 existing + 5 rate-limiting tests. |
| Backend `pytest -q --tb=short` (Run 2) | Local `swiftship_test` (`ADMIN_API_KEY` unset) | **PASS (`55 passed, 3 warnings` in `6.33s`)** | Deterministic repeat pass. |
| `scripts/validate_email_grounding.py` | Local seeded `swiftship_test` | **PASS** | All IDs, timestamps, and dollar amounts match PostgreSQL. |
| `pip-audit -r backend/requirements.txt` | Isolated `/tmp/audit-venv` | **PASS (`No known vulnerabilities found`)** | `pip check` also reported `No broken requirements found`. |
| `npm ci --dry-run` | Local `frontend/` | **FAIL (`Missing: picomatch@2.3.2`)** | Requires `--legacy-peer-deps` due to `zod@4.6.7` vs `@hookform/resolvers@3.10.0` (`P1-02`). |
| `npm run lint` (`eslint .`) | Local `frontend/` | **PASS (`0 errors, 0 warnings`)** | Non-interactive ESLint 9 flat config. |
| `npm run typecheck` (`tsc --noEmit`) | Local `frontend/` | **PASS (`0 errors`)** | Strict TypeScript. |
| `npm run test` (`vitest run`) | Local `frontend/` | **PASS (`2 files, 4 passed` in `628ms`)** | `api-client.test.ts` (2) + `operator-mode.test.tsx` (2). |
| `npm run build` (`next build`) | Local `frontend/` | **PASS (`12/12` routes)** | Compiled cleanly. |
| Playwright E2E (`npx playwright test`) | Isolated local stack (`18000` / `13000`) | **PASS (`7 passed` in `1.7s`)** | Includes Public Viewer & mobile viewport check (`375x812`). |
| Alembic Migration Lifecycle | Fresh `swiftship_audit_tmp` | **PASS** | Empty -> `a1b2c3d4e5f6` -> downgrade `32f984b4cea4` -> re-upgrade -> repeat `upgrade head`. |

---

## 2. Performance & Reliability Comparison

| Metric | Previous Baseline | Release 1 Audit Measurement | Delta / Notes |
|---|---|---|---|
| Cold reconciliation (`100` orders) | `78.47 ms` / `285` queries | `75.55 ms` / `285` queries | Unchanged query count (N+1 remains future Release 2 work). |
| Warm reconciliation (rerun) | `19.68 ms` / `65` queries | `23.42 ms` / `65` queries | Equivalent within local variance. |
| `build_financial_summary()` | `3.07 ms` / `10` queries | `4.48 ms` / `10` queries | Equivalent. |
| `build_control_tower_summary()` | `4.85 ms` / `9` queries | `5.45 ms` / `9` queries | Equivalent. |
| Rate-limiter DB overhead | N/A | `4.16 ms/req` (local PG) | Adds 1 `NullPool` connection per mutation on Vercel -> Supabase. |

---

## 3. Production Read-Only Verification (`https://swiftship-fde-challenge.vercel.app`)

| Endpoint | HTTP Status | Latency | Verified Output |
|---|---|---|---|
| `GET /api/health` | `200` | `3.151 s` | Healthy |
| `GET /api/health/db` | `200` | `1.985 s` | Connected |
| `GET /api/v1/reconciliation/runs` | `200` | `1.361 s` | Persisted run history |
| `GET /api/v1/reconciliation/summary` | `200` | `2.027 s` | `48` exceptions, `$1,196.8080` USD, AP recovery `$511.8080`, SLA `$685.0000`, `10` non-financial risks |
| `GET /api/v1/diagnostics/control-tower` | `200` | `1.582 s` | Healthy |
| `GET /dashboard` | `200` | `0.655 s` | Renders public dashboard |
