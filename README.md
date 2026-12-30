# SWIFTSHIP

**Enterprise Logistics Operations Intelligence and Financial Reconciliation Platform**

---

## Overview

SWIFTSHIP connects three disconnected logistics systems—ERP order exports (`CSV`/`JSON`), carrier tracking webhooks (`JSON`), and carrier billing ledgers (`CSV`/`JSON`)—to deterministically detect SLA breaches, billing overcharges, stalled shipments, and orphan/conflicting records using exact Python `Decimal` arithmetic and PostgreSQL `NUMERIC`.

---

## Architecture & Tech Stack

- **Frontend (`frontend/`)**: Next.js 15 (App Router), React 19, TypeScript (strict), Tailwind CSS v4, Lucide icons, Recharts. Presentation and workflow layer only—zero client-side financial calculations.
- **Backend (`backend/`)**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, psycopg v3. Modular monolith (`core`, `database`, `models`, `ingestion`, `reconciliation`, `seed`, `api`).
- **Database**: Supabase PostgreSQL (`DATABASE_URL` transaction pooler, `DIRECT_DATABASE_URL` for Alembic). Local development uses Docker PostgreSQL 16 (`docker-compose.yml`).
- **Deployment**: Vercel Services (`vercel.json`) routing `/api/:path*` to `backend/` (`main:app`) and `/(.*)` to `frontend/` (`nextjs`).

---

## Key Features & Routes

- **Operations Overview (`/dashboard`)**: Live KPIs (Total Exposure, SLA Breach Rate, Billing Overcharges, Quarantined Records), Recharts exposure charts, Top 3 Corrective Actions, and one-click reconciliation execution.
- **Exception Center (`/exceptions`)**: Searchable, filterable (carrier, tier, category, status) and sortable exception queue with inline side-by-side investigation.
- **Case Investigations (`/investigations`)**: Full side-by-side ERP order, tracking events, carrier invoices, currency/FX details, policy terms, and status transitions (`OPEN` → `INVESTIGATING` → `DISPUTE_READY` → `RESOLVED` / `ESCALATED`).
- **Source Ingestion (`/ingestion`)**: Idempotent CSV/JSON file upload, SHA-256 batch deduplication, and raw record lineage.
- **Data Quality (`/data-quality`)**: Quarantine queue with failure codes, validation stages, and original raw payloads.
- **Financials (`/financials`)**: Exposure breakdown by impact type and customer tier.
- **Audit Trail (`/audit`)**: Immutable audit logs for ingestion batches, reconciliation runs, and exception transitions.

---

## Local Setup, Seeding & Reconciliation

```bash
# 1. Start local PostgreSQL
docker compose up -d postgres

# 2. Configure and migrate backend
cd backend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
DIRECT_DATABASE_URL="postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship" .venv/bin/alembic upgrade head

# 3. Generate deterministic synthetic seed data and load idempotently
cd ..
backend/.venv/bin/python scripts/generate_seed_data.py
DATABASE_URL="postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship" backend/.venv/bin/python scripts/seed_db.py

# 4. Run backend API (port 8000)
cd backend
DATABASE_URL="postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship" .venv/bin/uvicorn main:app --reload --port 8000

# 5. Run frontend (in second terminal)
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

---

## Testing & Verification Commands

```bash
# Backend unit & PostgreSQL integration tests (30 tests)
cd backend && .venv/bin/pytest

# Email grounding validation against PostgreSQL
DATABASE_URL="postgresql+psycopg://swiftship:swiftship_local_dev@127.0.0.1:5432/swiftship" backend/.venv/bin/python scripts/validate_email_grounding.py

# Frontend lint, typecheck, Vitest unit tests, and production build
cd frontend && npm run lint && npm run typecheck && npm run test && npm run build
```

---

## Documentation & Deliverables

- [CUSTOMER_HANDOVER.md](CUSTOMER_HANDOVER.md) (and [docs/CUSTOMER_HANDOVER.md](docs/CUSTOMER_HANDOVER.md)) — VP of Operations handover pack
- [docs/TOP_THREE_DIAGNOSES.md](docs/TOP_THREE_DIAGNOSES.md) — Top 3 individual exception diagnoses
- [docs/CUSTOMER_EMAILS.md](docs/CUSTOMER_EMAILS.md) — Carrier dispute notice & customer update emails
- [docs/ASSIGNMENT_TRACEABILITY.md](docs/ASSIGNMENT_TRACEABILITY.md) — Parts A–D traceability matrix
- [docs/RECONCILIATION_METHODOLOGY.md](docs/RECONCILIATION_METHODOLOGY.md) — Matching, double-counting protection, and ranking rules
- [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) & [docs/API_SPECIFICATION.md](docs/API_SPECIFICATION.md)
- **Release 1 Security & Engineering Foundation:** [docs/RELEASE_1_ACCEPTANCE_REPORT.md](docs/RELEASE_1_ACCEPTANCE_REPORT.md), [docs/DEPENDENCY_SECURITY_REMEDIATION.md](docs/DEPENDENCY_SECURITY_REMEDIATION.md), [docs/FRONTEND_QUALITY_BASELINE.md](docs/FRONTEND_QUALITY_BASELINE.md), [docs/RATE_LIMITING_DESIGN.md](docs/RATE_LIMITING_DESIGN.md)

---

## Submission Checklist & Deployment Status

- **Public GitHub Repository**: `https://github.com/AyanBis/swiftship-fde-challenge` (`main`)
- **Live Public Dashboard URL**: https://swiftship-fde-challenge.vercel.app (deployed on Vercel Services with Supabase PostgreSQL + Private Vercel Blob)
- **Demo Dataset Disclaimer**: All orders, tracking events, invoices, and `carrier_policies` rates/penalties are **100% synthetic** across a `9.75`-day observation window (`2026-12-01` to `2026-12-11`) and do not represent actual SwiftShip operational data or contracts.
- **Limitations**: Vercel Serverless Functions enforce a 4.5 MB request body ceiling (enforced at 4 MB in `parser.py`); mutating endpoints require `X-API-Key` when `APP_ENV=production` while public read-only dashboard access requires no login or API key.

- [x] Phase 0–5C backend, Supabase PostgreSQL migrations, seed dataset, reconciliation engine, Control Tower, Drift detection, and Next.js dashboard complete and tested.
- [x] `CUSTOMER_HANDOVER.md`, `TOP_THREE_DIAGNOSES.md`, `CUSTOMER_EMAILS.md`, and all `docs/ANTBOX_*_ACCEPTANCE.md` reports grounded and verified.
- [x] Public GitHub repository published (`https://github.com/AyanBis/swiftship-fde-challenge`).
- [x] **Vercel + Supabase + Blob Production Deployment**: Live at https://swiftship-fde-challenge.vercel.app and verified via Playwright E2E and API/security acceptance tests.
