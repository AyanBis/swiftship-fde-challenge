# SWIFTSHIP — Final Production Release Runbook

**Release Date:** 2026-12-31  
**Repository:** `https://github.com/AyanBis/swiftship-fde-challenge`  
**Production URL:** `https://swiftship-fde-challenge.vercel.app`  
**Merge Commit:** `50d941732f934aa6665bdf161d2d7bf114396801` (PR #2)

## Executed Release Sequence
1. **Pre-Flight (Phase 0):** Verified PR #2 HEAD `0b36257e48d4904e23f82838910740b1f072bcf1` (`MERGEABLE`, all `6` checks `SUCCESS`), Vercel production env vars configured, and Supabase Alembic revision `32f984b4cea4`.
2. **Production Backup & Persistent Preservation (Phase 1):** Captured full 13-table logical snapshot `swiftship_prod_backup_rwiytqsmyuxiaopuzklu_20261231T121037Z.json` (`821,117` bytes, SHA-256 `7b1ad47c344829f78cd9c46e50816273f4ed4ab8940db66366d064ec1431d048`, pre-migration revision `32f984b4cea4`) and copied to two access-controlled persistent locations (`~/Backups/swiftship/` and `~/.swiftship_backups/`, `chmod 700/600`). Verified full restoration into an isolated PostgreSQL database (`swiftship_restore_verify`) and upgrade to `c3d4e5f6a7b8 (head)` with exact row-count and financial parity (`100` orders `$3,913.4996`, `99` invoices `$4,043.4775`, `48` exceptions, `38` financial impacts `$1,196.8080`).
3. **Production Migrations (Phase 2):** Executed `alembic upgrade head` using `DIRECT_DATABASE_URL`, advancing `32f984b4cea4` → `a1b2c3d4e5f6` → `b2c3d4e5f6a7` → `c3d4e5f6a7b8 (head)`. Verified `rate_limit_buckets` columns, exception composite indexes, and unchanged baseline (`100` orders, `48` exceptions, `$1,196.8080`).
4. **Merge & Main CI (Phase 3):** Merged PR #2 into `main` (`50d941732f934aa6665bdf161d2d7bf114396801`); `main` CI Run `52962387347` passed (`Backend` & `Frontend`).
5. **Vercel Deployment (Phase 4):** Auto-deployed `main` to `https://swiftship-fde-challenge-8p0tp2osg-ayan-biswas-projects-013684a1.vercel.app` (`dpl_2oqHRG1EQf1cxkqWdJhf2JeCmkrX`, `Ready`, `45s`), aliased to `https://swiftship-fde-challenge.vercel.app`.
6. **Live Acceptance (Phase 5):** Verified clean browser reviewer journey, API health, financial baseline, server-side filters, evidence panel, and `401` auth enforcement.

## Rollback Procedure (If Ever Required)
- **Application Rollback:** Promote previous Vercel production deployment (`https://swiftship-fde-challenge-p5kodkaxe-ayan-biswas-projects-013684a1.vercel.app`) via `vercel promote`.
- **Schema Rollback:** Run `alembic downgrade 32f984b4cea4` via `DIRECT_DATABASE_URL` (drops `ix_exceptions_*` indexes and `rate_limit_buckets` only, preserving all core logistics and financial tables).
