# SWIFTSHIP — Release 1 Security, Dependency, CI & Rate-Limiting Findings

**Branch:** `feat/release-1-security-foundation` @ `1d4cdc9301cfc06050f6b11233abe165e726d50b`

---

### P1-01 — GitHub Actions Backend CI Fails (`19 failed, 36 passed`)
- **Unique identifier:** `P1-01`
- **Severity:** `P1 — High`
- **Affected file/component:** `.github/workflows/ci.yml` (line 36: `ADMIN_API_KEY: ci-test-admin-key`)
- **Evidence:** GitHub Actions run `52836097077` (`https://github.com/AyanBis/swiftship-fde-challenge/actions/runs/52836097077`) failed in `Run backend test suite` with `19 failed, 36 passed, 3 warnings in 8.94s`. Failures are `assert 401 == 200` / `400` in `test_phase2_ingestion.py`, `test_phase3_reconciliation.py`, `test_phase9_matrix.py`, and `test_final_acceptance_matrix.py`.
- **Reproduction steps:** Trigger `.github/workflows/ci.yml` on push/PR, or run `ADMIN_API_KEY=ci-test-admin-key pytest` locally.
- **Business impact:** `main` branch protection cannot rely on CI; broken CI blocks safe merges and hides real regressions.
- **Recommended remediation:** Remove global `ADMIN_API_KEY` from the `backend` job `env:` in `.github/workflows/ci.yml` (let `test_security_and_storage.py` and `test_rate_limiting.py` set `ADMIN_API_KEY` via `monkeypatch`, or update integration test fixtures to pass `X-API-Key` when set).
- **Acceptance criteria:** GitHub Actions workflow run on `feat/release-1-security-foundation` passes `55/55` backend tests and exits `0`.

### P1-02 — Frontend Lockfile Fails `npm ci` Without `--legacy-peer-deps`
- **Unique identifier:** `P1-02`
- **Severity:** `P1 — High`
- **Affected file/component:** `frontend/package.json`, `frontend/package-lock.json` (`zod@4.6.7`, `@hookform/resolvers@^3.9.1`)
- **Evidence:** Running `cd frontend && npm ci --dry-run` fails with `npm error Missing: picomatch@2.3.2 from lock file`. Upgrading `zod` to `4.6.7` required `--legacy-peer-deps` because `@hookform/resolvers@3.10.0` declares a peer dependency on `zod@^3.x`.
- **Reproduction steps:** `cd frontend && npm ci --dry-run`
- **Business impact:** Standard Vercel builds or developer `npm ci` runs without `--legacy-peer-deps` fail or install inconsistent transitive trees.
- **Recommended remediation:** Upgrade `@hookform/resolvers` to a `zod@4`-compatible release (`@hookform/resolvers@^5.x`) and regenerate `frontend/package-lock.json` cleanly via `npm install` (without `--legacy-peer-deps`), then verify `npm ci --dry-run` succeeds. Also remove `--legacy-peer-deps` from `.github/workflows/ci.yml`.
- **Acceptance criteria:** `npm ci --dry-run` and `npm ci` succeed with exit code `0` without `--legacy-peer-deps`.

### P2-01 — Fixed-Window Rate Limiter Allows `2x` Burst Across Window Boundary
- **Unique identifier:** `P2-01`
- **Severity:** `P2 — Medium`
- **Affected file/component:** `backend/app/core/security.py` (`_UPSERT_BUCKET_SQL`, lines 26-39)
- **Evidence:** Isolated test on `swiftship_audit_tmp` sent `10` requests at `t=59s` and `10` requests at `t=120s`, resulting in `20` requests allowed across the window reset despite `RATE_LIMIT_MAX_RECONCILE = 10` per `60s`.
- **Reproduction steps:** Send `10` requests at `window_start + 59s` and `10` more at `window_start + 61s`.
- **Business impact:** An attacker can double the effective burst rate of expensive `/reconciliation/run` or `/ingestion/upload` calls at window boundaries.
- **Recommended remediation:** Use a sliding-window counter (weighted previous + current bucket) or token-bucket refill calculation in SQL, complemented by Vercel WAF rate-limiting rules at the edge.
- **Acceptance criteria:** Bursting across a `60s` boundary never exceeds `max_requests` within any rolling `60s` interval.

### P2-02 — `X-Forwarded-For` `parts[0]` Parsing Is Spoofable Behind Appending Proxies
- **Unique identifier:** `P2-02`
- **Severity:** `P2 — Medium`
- **Affected file/component:** `backend/app/core/security.py` (`resolve_client_ip`, lines 42-62)
- **Evidence:** When `trust_proxy=True` and `X-Vercel-Forwarded-For` / `X-Real-IP` are absent, `resolve_client_ip` returns `parts[0]` of `X-Forwarded-For`. Red-team test with `headers={"x-forwarded-for": "1.2.3.4, 203.0.113.5"}` returned attacker-controlled `1.2.3.4`.
- **Reproduction steps:** Send `X-Forwarded-For: 1.2.3.4` when `TRUST_PROXY_HEADERS=true` outside Vercel.
- **Business impact:** Callers can rotate arbitrary spoofed IPs in `X-Forwarded-For` to bypass rate limits completely.
- **Recommended remediation:** Parse `X-Forwarded-For` from the **right** (`parts[-1]` or right-most non-trusted-proxy IP) rather than `parts[0]`, and restrict trusted proxy parsing to `X-Vercel-Forwarded-For` when `settings.is_vercel` is true.
- **Acceptance criteria:** Spoofed left-most `X-Forwarded-For` entries cannot alter the resolved client IP.

### P2-03 — Fail-Open In-Memory Fallback Enables Distributed Rate-Limit Bypass
- **Unique identifier:** `P2-03`
- **Severity:** `P2 — Medium`
- **Affected file/component:** `backend/app/core/security.py` (`enforce_rate_limit`, lines 113-128)
- **Evidence:** On `SQLAlchemyError` (DB outage or unmigrated `rate_limit_buckets` table—which is currently unmigrated on live Supabase!), `enforce_rate_limit` logs a warning and falls back to per-instance `_RATE_BUCKETS`.
- **Reproduction steps:** Simulate `OperationalError` or run against a DB lacking `rate_limit_buckets` across 2 app instances (`app_a`, `app_b`); each instance allows its own full quota.
- **Business impact:** During DB degradation or before migration `a1b2c3d4e5f6` is applied to Supabase, concurrent Vercel containers each permit `N` requests independently.
- **Recommended remediation:** Apply migration `a1b2c3d4e5f6` via controlled Supabase deployment, enable Vercel WAF edge rate limiting on `/api/v1/reconciliation/run` and `/api/v1/ingestion/*`, and consider failing closed (`503`) on `/reconciliation/run` if the shared rate store is unreachable.
- **Acceptance criteria:** Shared rate limits hold at the edge even if PostgreSQL is degraded, and `rate_limit_buckets` exists in target environments.

### P2-04 — Unbounded Row Accumulation in `rate_limit_buckets`
- **Unique identifier:** `P2-04`
- **Severity:** `P2 — Medium`
- **Affected file/component:** `backend/app/models/security.py`, `backend/app/core/security.py`
- **Evidence:** Expired rows in `rate_limit_buckets` are never deleted (`11` rows remained in `swiftship_audit_tmp` after tests).
- **Reproduction steps:** Send requests from distinct IPs across multiple windows and query `SELECT count(*) FROM rate_limit_buckets`.
- **Business impact:** Steady table bloat over months of production traffic.
- **Recommended remediation:** Periodically prune expired rows (`DELETE FROM rate_limit_buckets WHERE window_start < now() - interval '1 hour'`) probabilistically (e.g., 1% of writes) or via scheduled cleanup, and add an index on `window_start`.
- **Acceptance criteria:** Expired buckets are pruned automatically without locking active requests.

### P2-05 — Shared `ADMIN_API_KEY` Lacks Per-Operator Identity Attribution
- **Unique identifier:** `P2-05`
- **Severity:** `P2 — Medium`
- **Affected file/component:** `backend/app/core/security.py`, `frontend/lib/operator-mode.tsx`
- **Evidence:** A single shared `ADMIN_API_KEY` is used for all operators; `AuditLog.actor` is not bound to an individual verified user identity.
- **Reproduction steps:** Inspect `backend/app/api/routes/auth.py` and `backend/app/core/security.py`.
- **Business impact:** Non-repudiation is limited; revoking one operator's access requires rotating the shared key for everyone.
- **Recommended remediation:** Plan scoped per-operator JWT/OIDC authentication (Release 2/3 roadmap) while keeping `X-API-Key` for automated pipelines.
- **Acceptance criteria:** `AuditLog.actor` records verified individual operator IDs.

### P2-06 — Remaining Frontend Dependency Advisories (`postcss` High, `next` Moderate, Dev Criticals)
- **Unique identifier:** `P2-06`
- **Severity:** `P2 — Medium`
- **Affected file/component:** `frontend/package.json`, `frontend/package-lock.json`
- **Evidence:** `npm audit --omit=dev` reports `2` remaining (`postcss <=8.5.22` high, `next` moderate); full `npm audit` reports `10` total (`3` critical in dev-only `vitest <=4.1.10`, `vite <=6.4.5`, `tinypool <=2.1.1`).
- **Reproduction steps:** `cd frontend && npm audit --omit=dev` and `npm audit`.
- **Business impact:** `postcss` is build-time CSS only (low runtime exploitability), but `vitest`/`vite` dev criticals and `next` moderate advisory will trigger strict scanner gates until upgraded.
- **Recommended remediation:** Upgrade `vitest` to `4.x` (`devDependency`) in the short term, and evaluate `next@16.x` upgrade in a dedicated compatibility spike.
- **Acceptance criteria:** `npm audit --omit=dev` and `npm audit` critical/high counts are zero or formally waived.

### P2-07 — GitHub Actions CI Hardening Gaps
- **Unique identifier:** `P2-07`
- **Severity:** `P2 — Medium`
- **Affected file/component:** `.github/workflows/ci.yml`
- **Evidence:** Workflow uses tag-pinned actions (`actions/checkout@v4`, `actions/setup-python@v5`, `actions/setup-node@v4`), lacks top-level `permissions: contents: read`, `concurrency:` cancel-in-progress, `timeout-minutes:`, uses Node `20` (emitting deprecation warning on Node 24 runners), and omits `scripts/validate_email_grounding.py`.
- **Reproduction steps:** Inspect `.github/workflows/ci.yml` and CI run `52836097077` annotations.
- **Business impact:** Over-permissive default `GITHUB_TOKEN`, wasted runner minutes on superseded pushes, and unverified email grounding in CI.
- **Recommended remediation:** Add `permissions: { contents: read }`, `concurrency`, `timeout-minutes: 15`, Node `22`/`24`, SHA-pin actions, and run `validate_email_grounding.py` in CI.
- **Acceptance criteria:** CI workflow passes with minimal permissions, concurrency cancellation, and zero runner deprecation warnings.

### P3-01 — Missing Client Address Collapses to `"unknown"` & Extra `NullPool` Connection Per Mutation
- **Unique identifier:** `P3-01`
- **Severity:** `P3 — Low`
- **Affected file/component:** `backend/app/core/security.py` (`resolve_client_ip`, `_check_db_rate_limit`)
- **Evidence:** `request.client=None` returns `"unknown"` (all missing-client callers share one bucket); `_check_db_rate_limit` opens its own `get_engine()` connection (`4.16ms` locally, `~0.48s` TLS RTT on Vercel `NullPool` -> Supabase) separate from the route's `get_db()` session.
- **Reproduction steps:** Pass `request.client=None` to `resolve_client_ip` and trace DB connections on a mutating route.
- **Business impact:** Minor latency overhead (`+1` `NullPool` handshake) on mutating routes in serverless production.
- **Recommended remediation:** Reuse the request's `Session` or accept the overhead only on low-frequency admin mutations while offloading high-volume throttling to Vercel WAF.
- **Acceptance criteria:** Mutating requests avoid redundant DB handshakes where practical.
