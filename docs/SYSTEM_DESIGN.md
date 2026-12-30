# SWIFTSHIP — System Design

**Status:** Phase 1 (Database Schema & Synthetic Data Foundation Implemented)  
**Architecture Style:** Modular Monolith

---

## 1. Architectural Overview

SWIFTSHIP is an enterprise Logistics Operations Intelligence and Financial Reconciliation Platform structured as a **two-service modular monolith** deployed in a single Vercel project via Vercel Services:

1. **Frontend Service (`frontend/`)**: Next.js (App Router, React, TypeScript strict mode, Tailwind CSS). Responsible solely for presentation, navigation, operator workflows, and typed API consumption. Never computes financial exposure, accruals, or reconciliation outcomes.
2. **Backend Service (`backend/`)**: Python 3.12 + FastAPI modular monolith (`main:app`). Houses all domain modules (`ingestion`, `reconciliation`, `exceptions`, `finance`, `diagnostics`, `services`), SQLAlchemy 2.x ORM models, and Alembic migrations.
3. **Database (`Supabase PostgreSQL`)**: Single source of truth for operational records, financial ledgers, exception states, and immutable audit events.
4. **Object Storage (`Vercel Blob`)**: Planned for Phase 1+ persistent storage of raw uploaded carrier invoices, WMS exports, and settlement files.

---

## 2. Deployment & Request Routing

- **Production (`vercel.json`)**:
  - `/api/:path*` routes directly to the `backend` service (`backend/main.py` -> `main:app`).
  - `/(.*)` routes to the `frontend` Next.js service.
- **Local Development (`frontend/next.config.ts`)**:
  - Next.js rewrites `/api/:path*` to `BACKEND_URL` (default `http://127.0.0.1:8000`) so browser requests use relative `/api/...` paths identically in local dev and production.

---

## 3. Database & Serverless Connection Strategy

- **Runtime (`DATABASE_URL`)**: Configured for Supabase's PgBouncer Transaction Pooler (port `6543`).
  - On Vercel (`VERCEL` env var set) or when `DB_POOL_MODE=serverless`, SQLAlchemy uses `NullPool` to avoid unbounded persistent connection pools across ephemeral serverless invocations.
  - `connect_args={"prepare_threshold": None}` disables `psycopg` v3 server-side prepared statements for PgBouncer transaction-mode compatibility.
- **Migrations (`DIRECT_DATABASE_URL`)**: Alembic (`backend/alembic/env.py`) uses `DIRECT_DATABASE_URL` (Supabase direct/session port `5432`) with fallback to `DATABASE_URL` for local PostgreSQL.

---

## 4. Modular Monolith Boundaries

| Module | Responsibility (Phase 0 / Planned Phase 1+) |
| :--- | :--- |
| `app/core` | Environment configuration (`pydantic-settings`), structured JSON logging, global error envelope |
| `app/database` | SQLAlchemy 2.x `Base`, naming conventions, serverless-safe session management |
| `app/ingestion` | *(Phase 1+)* Idempotent file parsing, SHA-256 deduplication, Vercel Blob manifest tracking |
| `app/reconciliation` | *(Phase 1+)* Deterministic matching across shipments, carrier invoices, and settlements |
| `app/exceptions` | *(Phase 1+)* Exception classification, severity scoring, and investigation state machine |
| `app/finance` | *(Phase 1+)* Exact `Decimal` financial exposure, variance, and accrual calculations |
| `app/diagnostics` | *(Phase 1+)* Data quality assertions, schema drift, and feed completeness checks |
| `app/services` | *(Phase 1+)* Transaction-scoped orchestration across domain modules |

---

## 5. Non-Negotiable Engineering Constraints

- **No floating-point financial math**: All monetary values use Python `Decimal` and PostgreSQL `NUMERIC`.
- **No unnecessary infrastructure**: No Kafka, Redis, Celery, or Kubernetes.
- **Strict secret isolation**: `DATABASE_URL`, `DIRECT_DATABASE_URL`, and `BLOB_READ_WRITE_TOKEN` are backend-only and never exposed to `NEXT_PUBLIC_*` variables.
