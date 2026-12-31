# SWIFTSHIP — Dependency Security Remediation Report

**Date:** 2026-12-31  
**Branch:** `feat/release-1-security-foundation`

---

## 1. Frontend Dependency Remediation (`frontend/package.json` & `package-lock.json`)

Baseline `npm audit --omit=dev` reported **4 production vulnerabilities** (`1` critical, `3` high):

| Package | Before | After | Advisories Addressed | Notes |
|---|---|---|---|---|
| `next` | `15.1.6` | `15.5.31` | Critical RCE/Auth Bypass/SSRF/DoS advisories (`GHSA-f82v-jwr5-mffw`, `GHSA-9qr9-h5gf-34mp`, `GHSA-p293-qw3h-jr36`, `GHSA-2xp9-vwfh-vxw4`, `GHSA-2464-fhr4-w9xw`, etc.) | Smallest compatible Next.js `15.x` patch release (`isSemVerMajor: false`). |
| `sharp` (transitive via `next`) | `<0.35.5` | Patched via `next@15.5.31` | `GHSA-f88m-g3jw-g9cj`, `GHSA-rgj7-g3m4-5g8c`, `GHSA-wq5f-xc86-pv6w` (high) | Resolved cleanly by `next@15.5.31`. |
| `zod` | `^3.24.1` (`3.25.76`) | `4.6.7` | `GHSA-mrhx-c7xc-m3w5` (high — memory exhaustion on constrained collections) | Upgraded `@hookform/resolvers` to `^7.1.2` for clean `zod@4` peer compatibility; `npm ci` passes without `--legacy-peer-deps`. |
| `vitest` & `@vitejs/plugin-react` (dev) | `^2.1.8` / `^4.3.4` | `^4.1.2` / `^5.0.0` | Eliminated all 3 dev-only critical advisories in `vitest`/`vite`/`tinypool` | `npm audit` (all dev+prod) now has **`0` criticals**. |

### Remaining Frontend Advisories (Documented & Mitigated)
After upgrading to `next@15.5.31` and `zod@4.6.7`, `npm audit --omit=dev` reports **0 critical** and **2 remaining** advisories (`1` high `postcss`, `1` moderate `next`):
- **`postcss <=8.5.22` (high — `GHSA-6g55-p6wh-862q`, `GHSA-r28c-9q8g-f849`):** Transitive build-time dependency inside `next@15.5.31`. Exploiting `sourceMappingURL` requires processing attacker-controlled CSS; SWIFTSHIP only compiles static first-party Tailwind CSS at build time and accepts zero user CSS input. Upgrading requires `next@16.5.3` (major breaking release), deferred to a dedicated framework upgrade.
- **`next` moderate (`9.3.4-canary.0 - 16.3.0-preview.10`):** Requires `next@16.5.3` (`isSemVerMajor: true`); deferred with zero critical exposure remaining.

**Verification:** `npm run typecheck` (`0` errors), `npm run test` (`2/2` passed), `npm run build` (`12/12` routes compiled).

---

## 2. Backend Python Dependency Remediation (`backend/requirements.txt`)

Baseline `pip-audit -r backend/requirements.txt` reported **30 known vulnerabilities across 4 packages**:

| Package | Before | After | Advisories Addressed |
|---|---|---|---|
| `fastapi` (and transitive `starlette`) | `0.115.6` (`starlette==0.41.3`) | `0.170.8` | `PYSEC-2026-1941`, `PYSEC-2026-1942`, `PYSEC-2026-161`, `PYSEC-2026-2280`, `PYSEC-2026-2281`, `PYSEC-2026-248`, `PYSEC-2026-249` |
| `python-multipart` | `0.0.20` | `0.0.37` | `PYSEC-2026-1852`, `PYSEC-2026-3036`, `PYSEC-2026-3037`, `PYSEC-2026-3038`, `PYSEC-2026-3039`, `PYSEC-2026-3040` |
| `python-dotenv` | `1.0.1` | `1.2.5` | `PYSEC-2026-2270` (`CVE-2026-28684`) |
| `pytest` (test runner) | `8.3.4` | `9.2.0` | `PYSEC-2026-1845` (`CVE-2025-71176`) |

**Verification:** `pip-audit -r backend/requirements.txt` reports **`No known vulnerabilities found`** (`0` remaining).
