# SWIFTSHIP — Release 2 Architecture & Bottleneck Audit

**Audit Date:** 2026-12-31  
**Branch / HEAD:** `feat/release-2-performance-architecture` (branched from `main` @ `582359e0950e72a3d97daf3454c3318026b491ca`)  
**Scope:** Performance, scalability, PostgreSQL architecture, ingestion throughput, API payloads, and frontend rendering.

---

## 1. Executive Architectural Verdict

SWIFTSHIP should **remain a modular monolith** (Next.js 15 + FastAPI + Supabase PostgreSQL + Vercel Blob). Measured evidence shows that **zero** bottlenecks justify introducing Redis, Celery, Kafka, separate microservices, or a separate analytics database. Every observed bottleneck stems from **row-by-row ORM round-trips, N+1 persistence queries, Python-side full-table aggregation, and over-fetched JSON payloads**—all solvable cleanly inside the existing FastAPI + PostgreSQL architecture.

---

## 2. Prioritized Findings Summary

| ID | Priority | Component | Summary |
|---|---|---|---|
| `R2-P0-01` | `P0` | Reconciliation Engine (`engine.py`) | N+1 `SELECT` + `SAVEPOINT` + per-row `INSERT` produces `56,019` SQL queries (`15.9s` local) at `10,000` orders, making remote serverless runs impossible at scale. |
| `R2-P0-02` | `P0` | Ingestion Pipeline (`pipeline.py`) | Row-by-row ORM/savepoint processing produces `7,111` SQL queries (`2.68s`) for `1,000` rows (`~7.1` queries/row), degrading per-row throughput as `Session` identity map grows. |
| `R2-P1-01` | `P1` | Financial Summary & Control Tower | `build_financial_summary()` & `build_control_tower_summary()` load all `exceptions` and `financial_impacts` into Python (`272.1ms` at `10k` vs `4.27ms` in PostgreSQL SQL `HashAggregate` — `63.7x` slower). |
| `R2-P1-02` | `P1` | Exception List API & Pagination | `GET /api/v1/reconciliation/exceptions` embeds full `evidence_json` (`53,189 B` for 48 rows, `26.9%` overhead) and lacks server-side search (`q`) and exposure sorting. |
| `R2-P1-03` | `P1` | PostgreSQL Composite Indexes | `exceptions` lacks composite `(carrier_code, detected_at DESC)` / `(status, detected_at DESC)` indexes and `tracking_events` / `invoices` lack covering reconciliation indexes. |
| `R2-P2-01` | `P2` | Frontend Bundle & Rendering | `/dashboard` First Load JS is `228 kB` (eagerly bundles `recharts`), `/exceptions` loads `limit: 200` and filters/sorts client-side. |
| `R2-P2-02` | `P2` | Concurrent Reconciliation Locking | `run_reconciliation()` lacks a PostgreSQL advisory lock, allowing concurrent triggers to duplicate evaluation work. |

---

## 3. Infrastructure Decision Matrix (Why No Redis / Kafka / Celery)

| Candidate | Verdict | Evidence-Based Rationale |
|---|---|---|
| **Redis** | **Not Justified** | PostgreSQL `HashAggregate` executes `10k` summary in `4.27ms`; `rate_limit_buckets` is already atomic in PostgreSQL; caching financial totals risks stale exposure without complex invalidation. |
| **Kafka / Celery** | **Not Justified** | Max upload is `4 MB` / `10,000` rows. Chunked `INSERT ... ON CONFLICT` reduces `1,000`-row ingestion from `~7,111` queries to `~20` queries (`< 250ms`), well within Vercel Function limits. |
| **Separate Analytics DB** | **Not Justified** | PostgreSQL 16 executes `10k` `GROUP BY` aggregations in `2.25ms–4.27ms`. |
| **Materialized Views** | **Defer to >100k orders** | Live SQL `GROUP BY` preserves real-time financial consistency (including immediate status transitions) in `< 5ms` at `10k` orders. |
