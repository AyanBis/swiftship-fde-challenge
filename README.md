# SWIFTSHIP — Enterprise Logistics Operations Intelligence & Financial Reconciliation Platform

**Live Production App:** https://swiftship-fde-challenge.vercel.app  
**Repository:** https://github.com/AyanBis/swiftship-fde-challenge  

SWIFTSHIP is a deterministic, auditable logistics operations intelligence and financial reconciliation platform built for the AntBox Forward Deployed Engineer assignment. It unifies fragmented ERP order exports, carrier tracking feeds, and carrier billing ledgers into a single PostgreSQL source of truth, surfacing exact financial exposure and root-cause evidence without manual spreadsheets.

---

## 1. Problem Statement & Solution

**Problem:** Logistics operators receive disconnected data across three systems—ERP order exports (CSV/JSON), carrier tracking webhooks (JSON with out-of-order and duplicate deliveries), and carrier billing invoices (CSV/JSON with mixed currencies, logical duplicates, and orphan charges). Discrepancies like SLA breaches, rate overcharges, cancelled-shipment billing, and stalled shipments go undetected or are double-counted.

**Solution:** SWIFTSHIP ingests all three feeds idempotently with SHA-256 batch deduplication and strict quarantine (`QUARANTINED` with explicit field-level failure codes), normalizes timestamps to UTC and currencies to USD via `Decimal`, runs a deterministic reconciliation engine protected by PostgreSQL advisory locks, and presents linked ERP + tracking + invoice evidence in a live Operations Control Tower.

---

## 2. Production Screenshots

### Control Tower & Operations Overview
![SWIFTSHIP Control Tower](docs/screenshots/01-control-tower.png)

### Reconciliation Exceptions & Server-Side Filtering
![SWIFTSHIP Exceptions](docs/screenshots/02-exceptions.png)

### Side-by-Side Evidence Investigation
![SWIFTSHIP Investigation](docs/screenshots/03-investigation.png)

### Data Quality & Quarantine Lineage
![SWIFTSHIP Data Quality](docs/screenshots/04-data-quality.png)

---

## 3. Architecture & Technology Stack

SWIFTSHIP is implemented as a **modular monolith** backed by PostgreSQL (`NUMERIC(12,4)` / `Python Decimal` for all financial math—zero floating-point money calculations):

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend** | Next.js `15.5.31`, React `19`, TypeScript, Tailwind CSS, Recharts, Zod | Public read-only Control Tower, Exceptions, Investigations, Financials, Ingestion, Data Quality, Audit, Settings |
| **Backend** | Python `3.12`, FastAPI, SQLAlchemy `2.0`, Alembic, Pydantic, `psycopg` | Chunked bulk ingestion, deterministic reconciliation, SQL-side financial aggregations, sliding-window rate limiter |
| **Database** | Supabase PostgreSQL (Transaction Pooler `:6543` runtime, Direct `:5432` migrations) | Source of truth for canonical orders, tracking, invoices, quarantine, exceptions, financial impacts, and audit logs |
| **Storage & Hosting** | Vercel (Next.js + FastAPI Services), Vercel Blob | Serverless deployment with private Blob upload support and local scratch fallback for tests |

---

## 4. Key Features & Modules
- **Ingestion Engine (`backend/app/ingestion/`):** 500-row chunked bulk ingestion with per-batch `FxRate` caching, natural-key prefetching, `pg_insert` bulk writes, row-level `SAVEPOINT` fallback, SHA-256 batch idempotency, and explicit quarantine (`MISSING_IDENTIFIER`, `MALFORMED_DATE`, `UNSUPPORTED_CURRENCY`, `INVALID_AMOUNT`, `CONFLICTING_RECORD`).
- **Reconciliation Engine (`backend/app/reconciliation/`):** Evaluates all four exception categories (`SLA_BREACH`, `BILLING_OVERCHARGE`, `STALLED_SHIPMENT`, `ORPHAN_OR_CONFLICT`), handles out-of-order tracking via `event_timestamp` chronology, selects deterministic primary invoices, avoids double-counting across overlapping rules, and guards concurrent runs with `pg_try_advisory_xact_lock`.
- **Financial & Control Tower Intelligence:** Separates **Cumulative Identified Exposure** (`$1,196.8080`), **Historical Disputed Billing / Potential AP Recovery** (`$511.8080`), **Illustrative SLA Penalty Exposure** (`$685.0000`), **Outstanding Unresolved Exposure**, **Resolved Exposure**, and **Non-Financial Operational Risks** (`10`).
- **Reviewer-First UX:** Public visitors can inspect every dashboard, filter, pagination page, evidence panel, and audit log without an API key; mutating operations require `X-API-Key` authorization.

---

## 5. Live Demo & Reviewer Access
1. Open **https://swiftship-fde-challenge.vercel.app** in a clean browser (no API key or login required).
2. Review **Operations Overview (`/dashboard`)** for exposure breakdown, observation-window disclosure (`9.75-day` sample), and feed health.
3. Open **Exceptions (`/exceptions`)** to filter by carrier, tier, category, status, or search `q`, and click any row to inspect ERP, tracking, and invoice evidence side by side.
4. Explore **Investigations (`/investigations`)**, **Financials (`/financials`)**, **Ingestion (`/ingestion`)**, **Data Quality (`/data-quality`)**, and **Audit Trail (`/audit`)**.

---

## 6. Local Setup

### Prerequisites
- Python `3.12+`, Node.js `22+`, PostgreSQL `16+` (or `docker compose up -d postgres`).

### Backend
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Configure DATABASE_URL, DIRECT_DATABASE_URL, APP_ENV, ADMIN_API_KEY
alembic upgrade head
uvicorn main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm ci
cp .env.example .env.local   # Configure BACKEND_URL=http://127.0.0.1:8000
npm run dev
```

---

## 7. API Documentation
When running locally, interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`. Full endpoint contracts are documented in [API_SPECIFICATION.md](docs/API_SPECIFICATION.md):
- `GET /api/health`, `GET /api/health/db`
- `GET /api/v1/reconciliation/summary`, `GET /api/v1/reconciliation/exceptions`, `GET /api/v1/reconciliation/exceptions/{id}`
- `POST /api/v1/reconciliation/run` *(requires `X-API-Key`)*
- `POST /api/v1/ingestion/upload`, `GET /api/v1/ingestion/batches`, `GET /api/v1/ingestion/quarantine`
- `GET /api/v1/diagnostics/control-tower`, `GET /api/v1/diagnostics/audit-logs`

---

## 8. Data & Reconciliation Methodology
All financial figures are computed server-side using `Decimal` and PostgreSQL `NUMERIC(12,4)`. Illustrative carrier policies and FX rates are explicitly flagged as illustrative; historical one-time disputed billing (`$511.8080`) is never extrapolated into monthly recurring savings. See [RECONCILIATION_METHODOLOGY.md](docs/RECONCILIATION_METHODOLOGY.md) and [BUSINESS_RULES.md](docs/BUSINESS_RULES.md).

---

## 9. Security
- **Authentication:** Fail-closed `X-API-Key` enforcement on all mutating endpoints in production (`401`/`403` on missing/invalid keys); public read routes remain open for reviewer inspection.
- **Rate Limiting:** PostgreSQL-backed sliding-window rate limiter (`rate_limit_buckets`) with trusted-proxy IP extraction and fail-closed mutation protection.
- **CORS & Uploads:** Explicit `CORS_ORIGINS` allowlist, `4 MB` bounded upload limit, UTF-8/CSV/JSON validation, and parameterized SQLAlchemy queries.

---

## 10. Testing & Verification
- **Backend (`pytest`):** `64 passed` (unit, integration, 10,000-row chunked ingestion, financial edge cases, concurrency/advisory-lock, rate-limiting, and security/SQLi tests).
- **Frontend:** `eslint .`, `tsc --noEmit`, Vitest (`4 passed`), `next build`, and Playwright E2E (`7 passed`).
- **CI/CD:** GitHub Actions (`SWIFTSHIP CI`) enforces backend `pytest`, Alembic migrations, email grounding validation, `pip-audit`, ESLint, TypeScript, Vitest, `next build`, and `npm audit`.

---

## 11. Assignment & Release Documentation Index
- **VP Operations Handover:** [CUSTOMER_HANDOVER.md](docs/CUSTOMER_HANDOVER.md)
- **System Design:** [SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md)
- **Assignment Traceability:** [ANTBOX_REQUIREMENT_TRACEABILITY_FINAL.md](docs/ANTBOX_REQUIREMENT_TRACEABILITY_FINAL.md)
- **Top 3 Diagnoses & Customer Emails:** [TOP_THREE_DIAGNOSES.md](docs/TOP_THREE_DIAGNOSES.md), [CUSTOMER_EMAILS.md](docs/CUSTOMER_EMAILS.md)
- **Demo Script & Technical Q&A:** [DEMO_AND_TECHNICAL_QA.md](docs/DEMO_AND_TECHNICAL_QA.md), [FINAL_DEMO_SCRIPT.md](docs/FINAL_DEMO_SCRIPT.md)
- **Stretch Features Pack:** [STRETCH_IMPLEMENTATION_AUDIT.md](docs/STRETCH_IMPLEMENTATION_AUDIT.md), [STRETCH_FEATURES_ACCEPTANCE_REPORT.md](docs/STRETCH_FEATURES_ACCEPTANCE_REPORT.md), [STRETCH_TEST_RESULTS.md](docs/STRETCH_TEST_RESULTS.md)
- **Release & Audit Pack:** [FINAL_RELEASE_GO_NO_GO_AUDIT.md](docs/FINAL_RELEASE_GO_NO_GO_AUDIT.md), [FINAL_RELEASE_RUNBOOK.md](docs/FINAL_RELEASE_RUNBOOK.md), [FINAL_RELEASE_ACCEPTANCE_CHECKLIST.md](docs/FINAL_RELEASE_ACCEPTANCE_CHECKLIST.md)

---

## 12. Limitations & Accepted Risks
- Dataset and carrier rate cards/SLA penalties are synthetic and illustrative (`9.75-day` observation window).
- `next@15.5.31` and its bundled build-time `postcss@8.4.31` retain accepted advisories deferred to Release 3 (`next@16.5.3+` major upgrade).
