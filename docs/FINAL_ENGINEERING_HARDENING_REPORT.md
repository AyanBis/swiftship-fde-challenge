# SWIFTSHIP — Final Engineering Hardening Report

**Date:** 2026-12-31  
**Repository:** `https://github.com/AyanBis/swiftship-fde-challenge`  
**Production URL:** `https://swiftship-fde-challenge.vercel.app`  
**Audited `main` Commit:** `d1767ef1e57afcc1ee0bc5b34d2a0d3f5acb1e6d` (plus E2E selector fix in `frontend/tests/e2e/journeys.spec.ts`)  
**Production Alembic Head:** `c3d4e5f6a7b8`

---

## 1. Database & Recovery Hardening (`PASS`)
- **Transaction & Concurrency Controls:** Verified `SAVEPOINT` fallback, interrupted batch resume, duplicate/conflict quarantine, and `pg_try_advisory_xact_lock` concurrency guard (`64/64` backend `pytest` passed in `29.10s`).
- **Backup Preservation & Restore:** Verified `swiftship_prod_backup_rwiytqsmyuxiaopuzklu_20261231T121037Z.json` (`821,117` bytes, SHA-256 `7b1ad47c344829f78cd9c46e50816273f4ed4ab8940db66366d064ec1431d048`) in two persistent directories (`~/Backups/swiftship/`, `~/.swiftship_backups/`) and verified full restoration + `alembic upgrade head` into isolated PostgreSQL (`100` orders `$3,913.4996`, `99` invoices `$4,043.4775`, `48` exceptions, `38` financial impacts `$1,196.8080`).

## 2. Financial & Reconciliation Integrity (`PASS`)
- Independently reproduced exact baseline on isolated PostgreSQL: `48` exceptions, `$1,196.8080` cumulative identified exposure, `$511.8080` historical disputed billing / potential AP recovery, `$685.0000` illustrative SLA penalty exposure, `10` non-financial operational risks, `17` quarantined records.
- Email grounding check passed: `GROUNDING PASSED: All IDs, timestamps, and dollar amounts in docs/CUSTOMER_EMAILS.md match PostgreSQL.`
- Verified edge cases (`test_final_hardening_pass.py`): `Decimal` / `NUMERIC(12,4)`, missing FX (`ZZZ`), zero-value invoice, negative adjustment (`-15.00`), duplicate invoice, duplicate tracking event, out-of-order tracking, `+05:30` timezone normalization, and post-resolution idempotent re-runs.

## 3. Independently Reproduced Performance Benchmarks (Isolated PostgreSQL)

| Workload | Ingestion (ms / SQL / Peak Mem) | Cold Recon (ms / SQL) | Warm Recon (ms / SQL) | SQL Agg (ms / SQL) | Status |
|---|---:|---:|---:|---:|---|
| `100` orders | `225.1ms` / `24q` / `5.25 MB` | `59.0ms` / `19q` | `8.3ms` / `17q` | `2.8ms` / `7q` | `PASS` |
| `1,000` orders | `1,741.6ms` / `30q` / `24.88 MB` | `391.2ms` / `19q` | `35.5ms` / `17q` | `3.9ms` / `7q` | `PASS` |
| `10,000` orders | `17,973.4ms` / `138q` / `35.98 MB` | `4,062.7ms` / `25q` | `230.9ms` / `17q` | `19.0ms` / `7q` | `PASS` |

*(Note: Ingestion timing includes Python `tracemalloc` overhead; these are isolated PostgreSQL benchmarks, not guaranteed production latency.)*

- **Live API Payload Size (`limit=50`):** `include_evidence=false` = `39,782` bytes vs `include_evidence=true` = `53,206` bytes (`25.2%` reduction).

## 4. Remediation Summary
- **P0 / P1 Application Defects:** None found.
- **Test Selector Fix:** Updated `frontend/tests/e2e/journeys.spec.ts` lines 22–23 (`getByRole("heading", { name: /Tracking Events/ })`, `getByRole("heading", { name: /Carrier Invoices/ })`) to avoid strict-mode ambiguity when an exception has `0` linked tracking events/invoices (`7 passed` Playwright E2E).
- **P2 Accepted Risks:** `next@15.5.31` / bundled build-time `postcss@8.4.31` advisories (`ACCEPTED RISK`, deferred to Release 3 Next 16 upgrade) and shared `operator:<hash>` attribution (`ACCEPTED RISK`).
