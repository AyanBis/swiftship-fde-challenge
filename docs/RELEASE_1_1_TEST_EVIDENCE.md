# SWIFTSHIP — Release 1.1 Test Evidence

**Branch:** `fix/release-1-audit-remediation`  
**Date:** 2026-12-31

---

| Check | Scope / Environment | Result |
|---|---|---|
| Alembic Migration Lifecycle | `swiftship_test` (`upgrade head` -> `downgrade a1b2c3d4e5f6` -> `upgrade head`) | **PASS** |
| Backend `pytest -q --tb=short` (Run 1) | Isolated `swiftship_test` | **PASS (`56 passed, 3 warnings`)** |
| Backend `pytest -q --tb=short` (Run 2) | Isolated `swiftship_test` | **PASS (`56 passed, 3 warnings`)** |
| `pip check` & `pip-audit` | `backend/requirements.txt` | **PASS (`0` vulnerabilities)** |
| `scripts/validate_email_grounding.py` | Seeded `swiftship_test` | **PASS (`GROUNDING PASSED`)** |
| Frontend `npm ci` (no flags) | `frontend/package-lock.json` | **PASS** |
| Frontend `npm ls --depth=0` | `frontend/` | **PASS (`0` peer errors)** |
| Frontend `npm run lint` | `eslint .` | **PASS (`0` errors, `0` warnings)** |
| Frontend `npm run typecheck` | `tsc --noEmit` | **PASS (`0` errors)** |
| Frontend `npm run test` | `vitest run` (`v4.1.12`) | **PASS (`2` files, `4 passed`)** |
| Frontend `npm run build` | `next build` | **PASS (`12/12` routes)** |
| Playwright E2E | Isolated local `18000`/`13000` | **PASS (`7 passed`)** |
| GitHub Actions CI | `fix/release-1-audit-remediation` | **Verified after push** (see final report) |
