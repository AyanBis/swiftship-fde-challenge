# SWIFTSHIP — 5–7 Minute Demo Script, Technical Evaluation Q&A & Backlog

## 1. Live Product Demo Script (5–7 Minutes)
**Target URL:** https://swiftship-fde-challenge.vercel.app (clean browser, no API key required)

| Time | Screen / Route | What to Show & Explain |
|---|---|---|
| **0:00–0:45** | Intro | Frame the business problem: disconnected ERP orders, carrier tracking webhooks, and multi-currency billing ledgers cause silent overcharges and missed SLAs. |
| **0:45–1:45** | `/dashboard` | Show `Public Viewer` + `DB: Connected`. Highlight **Cumulative Identified Exposure** (`$1,196.8080`), **Potential AP Recovery** (`$511.8080`), **Illustrative SLA Penalty** (`$685.0000`), and **10 Non-Financial Risks**, plus the `9.75-day` observation-window disclosure. |
| **1:45–3:00** | `/exceptions` | Filter server-side by `UPS` (`18 of 18`), `ENTERPRISE`, `SLA_BREACH`, or `q` search; explain deterministic `detected_at DESC, id ASC` pagination and why `include_evidence=false` keeps list payloads lean. |
| **3:00–4:15** | `/exceptions` (Panel) & `/investigations` | Click a row to open the side-by-side **ERP Order Record**, **Tracking Timeline**, and **Billing Invoice** evidence panel; show grounded top-3 diagnoses and ready-to-send emails. |
| **4:15–5:00** | `/financials` | Explain `Decimal` / PostgreSQL `NUMERIC(12,4)` precision, primary-invoice selection, and why cancelled-shipment + duplicate-invoice rules never double-count exposure. |
| **5:00–6:00** | `/ingestion` & `/data-quality` | Show SHA-256 batch lineage and the `17` quarantined records with exact field-level failure codes (`UNSUPPORTED_CURRENCY`, `CONFLICTING_RECORD`, `MALFORMED_DATE`). |
| **6:00–7:00** | `/audit` & Architecture | Show immutable audit trail + read-only `Operator Sign-In` lock; summarize why the PostgreSQL-backed modular monolith beats premature microservices. |

---

## 2. Technical Evaluation Q&A

- **Architecture (Why this stack & modular monolith?):** Next.js 15 + FastAPI + Supabase PostgreSQL delivers strict frontend/backend separation while avoiding distributed-transaction overhead, Redis, or Kafka. All financial math lives in Python/PostgreSQL—never in browser JavaScript.
- **Ingestion (How does idempotency work?):** File-level SHA-256 prevents duplicate batch reprocessing; record-level `(carrier_code, source_event_id)` / `(carrier_code, source_invoice_id)` / `source_order_id` constraints separate exact `DUPLICATE` webhook deliveries from differing `CONFLICT` payloads (quarantined).
- **Database (Why PostgreSQL `NUMERIC` & Python `Decimal`?):** Binary floating-point (`float`) introduces rounding drift (`0.1 + 0.2 != 0.3`). `NUMERIC(12,4)` + `Decimal.quantize(Decimal("0.0001"), ROUND_HALF_UP)` guarantees exact ledger reconciliation.
- **Reconciliation (How are discrepancies & out-of-order events handled?):** Tracking chronology is sorted by `event_timestamp` (not `received_at`), while `received_at` is preserved for auditability. Four deterministic evaluators (`SLA_BREACH`, `BILLING_OVERCHARGE`, `STALLED_SHIPMENT`, `ORPHAN_OR_CONFLICT`) run against persisted canonical tables.
- **Performance (What changed in Release 2?):**

| Benchmark Workload (Isolated PostgreSQL) | Before | After | Mechanism |
|---|---:|---:|---|
| `1,000`-order cold reconciliation | `5,619` queries | `19` queries | Key prefetching + chunked `INSERT ... ON CONFLICT ... RETURNING` |
| `10,000`-order cold reconciliation | `56,019` queries | `25` queries | Bulk persistence + SQL `GROUP BY` financial summary |
| `10,000`-order warm reconciliation | `9,684` queries | `17` queries | Set-based existence checks |
| `10,000`-row CSV ingestion | `~71,000` queries | `159` queries (`35.87 MB` peak) | 500-row chunks + per-batch `FxRate` cache |

*(Note: Benchmarks were measured on isolated test infrastructure, not production SLA guarantees.)*

- **Concurrency (How does advisory locking work?):** `run_reconciliation` acquires `pg_try_advisory_xact_lock` so concurrent `/reconciliation/run` calls fail cleanly with `409` instead of racing.
- **Security (Public Viewer vs Operator Auth):** Read endpoints are public for frictionless reviewer evaluation; all mutating endpoints enforce fail-closed `X-API-Key` validation + PostgreSQL sliding-window rate limiting (`rate_limit_buckets`).
- **Financials (Preventing double counting):** Primary invoice selection is deterministic; cancelled-shipment overcharges and duplicate-invoice overcharges attribute cleanly to their respective invoice `FinancialImpact` keys (`(exception_id, impact_type, invoice_id)`).
- **Reliability (Carrier feed failure):** `control_tower` flags stale feeds (`> 24h` without ingestion), quarantine preserves bad rows without halting valid rows in the same batch, and failed batches can be retried idempotently.
- **Scalability (What changes at `100,000` orders?):** Move ingestion/reconciliation execution off synchronous serverless HTTP request timeouts into a background worker/queue (e.g. Vercel Queues / Daemons) and partition `raw_records` / `tracking_events` by time.

---

## 3. Retained Technical Debt Backlog (Post-Submission)

| Item | Planned Action | Target Timing |
|---|---|---|
| **Next.js `15.5.31` / bundled `postcss@8.4.31`** | Upgrade to `next@16.5.3+` with full Playwright regression | Release 3 |
| **Automated backup retention** | Schedule automated encrypted `pg_dump` / Supabase PITR verification | Post-release operations |
| **Monitoring & alerting** | Add latency, 5xx, and stale-feed alerts | Post-submission |
| **Production telemetry** | Collect p50/p95 query and serverless duration metrics | Post-release |
| **Individual operator attribution** | Replace shared `operator:<hash>` with per-user OAuth/JWT identity | Future security milestone |
