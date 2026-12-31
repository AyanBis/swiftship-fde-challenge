# SWIFTSHIP — Release 1 Remediation Plan

**Target Branch:** `feat/release-1-security-foundation`  
**Audit Decision:** **C. NOT APPROVED** until `P1-01` and `P1-02` are resolved.

---

## Sequence 1 — Merge Blockers (`P1`, Required Before Merge to `main`)

1. **Fix GitHub Actions Backend CI (`P1-01`):**
   - Remove global `ADMIN_API_KEY: ci-test-admin-key` from `.github/workflows/ci.yml` `backend.env` so unauthenticated integration test fixtures run cleanly while `test_security_and_storage.py` and `test_rate_limiting.py` test `ADMIN_API_KEY` via `monkeypatch`.
   - Re-push `feat/release-1-security-foundation` and verify the GitHub Actions run passes `100%`.
2. **Fix Frontend Lockfile & Peer Dependencies (`P1-02`):**
   - Upgrade `@hookform/resolvers` to a `zod@4`-compatible version (e.g. `^5.x`) in `frontend/package.json`.
   - Regenerate `frontend/package-lock.json` using standard `npm install` (no `--legacy-peer-deps`), verify `npm ci --dry-run` exits `0`, and remove `--legacy-peer-deps` from `.github/workflows/ci.yml`.

---

## Sequence 2 — Rate-Limiting & CI Hardening (`P2`, Recommended Before/Immediately After Merge)

3. **Fix `X-Forwarded-For` Right-Most Parsing (`P2-02`):** Update `resolve_client_ip()` in `backend/app/core/security.py` to avoid trusting left-most `X-Forwarded-For` entries outside Vercel.
4. **Address Fixed-Window Boundary Burst & Stale Bucket Pruning (`P2-01`, `P2-04`):** Add sliding-window weighting or token bucket + periodic `DELETE` pruning on `rate_limit_buckets` with an index on `window_start`.
5. **Harden `.github/workflows/ci.yml` (`P2-07`):** Add `permissions: { contents: read }`, `concurrency`, `timeout-minutes: 15`, Node `22`/`24`, SHA-pinned actions, and `scripts/validate_email_grounding.py`.
6. **Edge Rate Limiting + Controlled Migration (`P2-03`):** Enable Vercel WAF rate-limiting rules on mutation routes and apply Alembic migration `a1b2c3d4e5f6` to Supabase during controlled release deployment.
7. **Upgrade Dev Dependencies (`P2-06`):** Upgrade `vitest` to `4.x` to eliminate dev-only critical advisories; plan `next@16.x` spike separately.

---

## Sequence 3 — Next Major Release (`P2`/`P3` Backlog)

8. **Per-Operator Identity & RBAC (`P2-05`):** Replace shared `ADMIN_API_KEY` operator access with scoped user authentication for verifiable `AuditLog.actor` attribution.
9. **Optimize Rate-Limit DB Overhead (`P3-01`):** Reuse request DB session or rely on Vercel WAF for high-frequency throttling.
