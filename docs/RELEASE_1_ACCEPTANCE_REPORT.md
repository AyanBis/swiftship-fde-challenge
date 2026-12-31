# SWIFTSHIP — Release 1 Acceptance Report

**Branch:** `feat/release-1-security-foundation`  
**Starting Commit SHA:** `fd1ab19` (`main`)  
**Scope:** Security Hardening & Engineering Foundation (Phases 0–8)

---

## 1. Commit Lineage
- **Starting Commit (`main`):** `fd1ab19`
- **Feature Branch:** `feat/release-1-security-foundation` (pushed to `origin/feat/release-1-security-foundation`; `main` was not pushed or auto-deployed).

## 2. Modified & Added Files
- **CI & Repo Hygiene:** `.github/workflows/ci.yml`, `.gitignore`, removed empty root placeholders (`src/`, `dashboard/`, `database/`, `tests/`, 0-byte `requirements.txt`), untracked `frontend/tsconfig.tsbuildinfo`.
- **Backend Security & Rate Limiting:** `backend/requirements.txt`, `backend/app/core/config.py`, `backend/app/core/security.py`, `backend/app/models/security.py`, `backend/app/models/__init__.py`, `backend/app/api/routes/auth.py`, `backend/app/api/routes/v1.py`, `backend/alembic/versions/a1b2c3d4e5f6_release1_rate_limit_buckets.py`, `backend/tests/test_rate_limiting.py`.
- **Frontend Dependencies, Linting & Public Read-Only UX:** `frontend/package.json`, `frontend/package-lock.json`, `frontend/eslint.config.mjs`, `frontend/lib/operator-mode.tsx`, `frontend/lib/api-client.ts`, `frontend/components/layout/app-shell.tsx`, `frontend/components/layout/topbar.tsx`, `frontend/components/dashboard/exception-detail-panel.tsx`, `frontend/app/dashboard/page.tsx`, `frontend/app/ingestion/page.tsx`, `frontend/tests/unit/operator-mode.test.tsx`, `frontend/tests/e2e/journeys.spec.ts`.
- **Documentation:** `README.md`, `docs/PRODUCT_AUDIT_REPORT.md`, `docs/TECHNICAL_DEBT_REGISTER.md`, `docs/SECURITY_REVIEW.md`, `docs/PERFORMANCE_BASELINE.md`, `docs/PRODUCT_EVOLUTION_ROADMAP.md`, `docs/DEPENDENCY_SECURITY_REMEDIATION.md`, `docs/FRONTEND_QUALITY_BASELINE.md`, `docs/RATE_LIMITING_DESIGN.md`, `docs/RELEASE_1_ACCEPTANCE_REPORT.md`.

## 3. Dependency Changes
- **Frontend:** `next` `15.1.6` -> `15.5.31`, `zod` `^3.24.1` -> `4.6.7`, added devDependencies `eslint@^9`, `eslint-config-next@15.5.31`.
- **Backend:** `fastapi` `0.115.6` -> `0.170.8`, `python-dotenv` `1.0.1` -> `1.2.5`, `python-multipart` `0.0.20` -> `0.0.37`, `pytest` `8.3.4` -> `9.2.0`.

## 4. Vulnerabilities Resolved & Remaining
- **Backend (`pip-audit -r backend/requirements.txt`):** `30` -> **`0` known vulnerabilities**.
- **Frontend (`npm audit --omit=dev`):** `4` (`1` critical, `3` high) -> **`2` remaining** (`0` critical; `1` high `postcss <=8.5.22` build-time CSS only, `1` moderate `next` requiring major `16.5.3` upgrade — documented & mitigated in `docs/DEPENDENCY_SECURITY_REMEDIATION.md`).

## 5. CI Workflow Configuration
- Created `.github/workflows/ci.yml` covering:
  - **Backend job:** Python 3.12, isolated `postgres:16-alpine` service container, `pip-audit`, `alembic upgrade head`, `pytest -q --tb=short`.
  - **Frontend job:** Node 20, `npm ci --legacy-peer-deps`, `npm run lint`, `npm run typecheck`, `npm run test`, `npm run build`, `npm audit --omit=dev --audit-level=critical`.
- Note: Workflow has been committed and pushed on `feat/release-1-security-foundation`; GitHub Actions execution happens on GitHub upon push/PR.

## 6. Rate-Limiting Architecture
- Shared PostgreSQL fixed-window `rate_limit_buckets` table using atomic `INSERT ... ON CONFLICT DO UPDATE ... RETURNING request_count`.
- Trusted proxy IP resolution (`X-Vercel-Forwarded-For` -> `X-Real-IP` -> `X-Forwarded-For`) honored only when `VERCEL` or `TRUST_PROXY_HEADERS=true`; untrusted headers are ignored.
- Privacy-preserving `SHA-256(route_group:client_ip)` bucket keys; graceful fallback to per-instance memory window on `SQLAlchemyError`.

## 7. Public Viewer Behavior
- Default mode is `public_viewer`: `Topbar` displays `Public Viewer`, `/dashboard` replaces `Run Reconciliation` with `Read-Only (Operator Sign-In)`, `/ingestion` displays a `Public Viewer Mode:` notice instead of active upload submission, and `ExceptionDetailPanel` hides lifecycle mutation buttons.
- Operators unlock `Operator Mode` for their browser `sessionStorage` via `GET /api/v1/auth/status` without bundling `ADMIN_API_KEY`.

## 8. Backend Test Results
- `pytest -q --tb=short` (run twice against isolated `swiftship_test`): **`55 passed, 0 failed`** (`4.03s` and `3.98s`).
- `scripts/validate_email_grounding.py` (against seeded `swiftship_test`): **`GROUNDING PASSED`**.

## 9. Frontend Test Results
- `npm run lint` (`eslint .`): **`0 errors, 0 warnings`**.
- `npm run typecheck` (`tsc --noEmit`): **`0 errors`**.
- `npm run test` (`vitest run`): **`2` test files, `4 passed`**.
- `npm run build` (`next build`): **`12/12` routes compiled**.
- `npx playwright test` (isolated local backend `18000` + Next.js `13000`): **`7 passed`** (including `6. Public Viewer read-only behavior & responsive mobile viewport`).

## 10. Known Limitations
- Alembic migration `a1b2c3d4e5f6` (`rate_limit_buckets`) has been applied to isolated local `swiftship_test` only; production Supabase has **not** been migrated (by design — `security.py` falls back cleanly to memory until migrated).
- `postcss` (`high`) and `next` (`moderate`) remaining advisories require a major `next@16.x` upgrade.
- Production `vercel.app` still serves `main` (`f231f45`) until `feat/release-1-security-foundation` is merged and deployed.
