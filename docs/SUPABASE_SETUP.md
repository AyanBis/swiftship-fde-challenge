# SWIFTSHIP — Supabase Setup & Verification Guide

This guide explains how to initialize your Supabase PostgreSQL database using [SUPABASE_SCHEMA.sql](SUPABASE_SCHEMA.sql) (generated directly from Alembic revisions `ff31dad23d37` → `82114175e8b5` → `32f984b4cea4`) and verify connectivity.

---

## 1. Execute Schema in Supabase SQL Editor

1. Open your Supabase project dashboard → **SQL Editor** → **New query**.
2. Copy the entire contents of `docs/SUPABASE_SCHEMA.sql` and paste it into the editor.
3. Click **Run**.
   - The script executes inside a single `BEGIN; ... COMMIT;` transaction.
   - It creates all 12 domain tables (`carrier_policies`, `fx_rates`, `ingestion_batches`, `raw_records`, `quarantine_records`, `orders`, `tracking_events`, `invoices`, `reconciliation_runs`, `exceptions`, `financial_impacts`, `audit_logs`) plus `alembic_version` stamped at `32f984b4cea4`.

---

## 2. Verify Tables and Alembic Revision in Supabase SQL Editor

Run this read-only verification query in the Supabase SQL Editor:

```sql
-- 1. Confirm Alembic head revision
SELECT version_num FROM alembic_version;
-- Expected: 32f984b4cea4

-- 2. Confirm all 12 domain tables exist in public schema
SELECT tablename
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY tablename;
```

---

## 3. Configure `backend/.env` Locally (Without Exposing Secrets)

1. In the Supabase Dashboard, click **Connect** → **Transaction pooler** (port `6543`) and note the pooler hostname (e.g. `aws-0-<region>.pooler.supabase.com`).
2. Edit `backend/.env` locally (gitignored):
   - `DATABASE_URL=postgresql+psycopg://postgres.rwiytqsmyuxiaopuzklu:<DB_PASSWORD>@<POOLER_HOST>:6543/postgres?sslmode=require`
   - `DIRECT_DATABASE_URL=postgresql+psycopg://postgres:<DB_PASSWORD>@db.rwiytqsmyuxiaopuzklu.supabase.co:5432/postgres?sslmode=require`
   - `DB_POOL_MODE=serverless`

---

## 4. Verify Local Connectivity & Alembic Parity

From `~/Desktop/ANTBOX_FDE_CHALLENGE/backend`:

```bash
# Test runtime Transaction Pooler connectivity
.venv/bin/python -c "from app.database.session import check_database_connectivity; print(check_database_connectivity())"

# Confirm Alembic recognizes head revision with zero pending schema drift
.venv/bin/alembic current
.venv/bin/alembic check
```

---

## 5. Seed Illustrative Demo Data (Optional, Non-Destructive)

Once schema parity is verified, you may load the clearly labelled synthetic demo dataset (`seed=20261230`) into Supabase without `--reset`:

```bash
cd ~/Desktop/ANTBOX_FDE_CHALLENGE
backend/.venv/bin/python scripts/seed_db.py
```

And run reconciliation once via `POST /api/v1/reconciliation/run` (or click **Run Reconciliation** on `/dashboard`).

---

## 6. Production Security: Enable Supabase RLS (Recommended)

Because SWIFTSHIP's frontend never uses the Supabase public `anon` client and all database access goes through the FastAPI backend (`postgres` role), enable Row Level Security on all 12 `public` tables in the Supabase SQL Editor to block unauthenticated PostgREST Data API access:

```sql
ALTER TABLE carrier_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE fx_rates ENABLE ROW LEVEL SECURITY;
ALTER TABLE ingestion_batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE raw_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE quarantine_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE tracking_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE reconciliation_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE exceptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE financial_impacts ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
```
