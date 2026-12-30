-- =============================================================================
-- SWIFTSHIP Seed Verification Queries (Read-Only)
-- Run in Supabase SQL Editor after executing docs/SUPABASE_SEED.sql
-- =============================================================================

-- 1. Expected exact row counts across all 8 seeded tables
SELECT 'carrier_policies' AS table_name, COUNT(*) AS row_count, 6 AS expected_count FROM carrier_policies
UNION ALL
SELECT 'fx_rates', COUNT(*), 5 FROM fx_rates
UNION ALL
SELECT 'ingestion_batches', COUNT(*), 3 FROM ingestion_batches
UNION ALL
SELECT 'raw_records', COUNT(*), 507 FROM raw_records
UNION ALL
SELECT 'quarantine_records', COUNT(*), 17 FROM quarantine_records
UNION ALL
SELECT 'orders', COUNT(*), 100 FROM orders
UNION ALL
SELECT 'tracking_events', COUNT(*), 285 FROM tracking_events
UNION ALL
SELECT 'invoices', COUNT(*), 99 FROM invoices
ORDER BY table_name;

-- 2. Expected financial source totals (USD)
SELECT
    COUNT(*) AS order_count,
    SUM(expected_shipping_cost) AS total_expected_shipping_cost_usd
FROM orders;

SELECT
    COUNT(*) AS invoice_count,
    SUM(billed_amount) AS total_billed_amount_usd
FROM invoices;

-- 3. Raw record ingestion status breakdown (Expected: ACCEPTED=484, CONFLICT=3, DUPLICATE=6, QUARANTINED=14)
SELECT ingestion_status, COUNT(*) AS row_count
FROM raw_records
GROUP BY ingestion_status
ORDER BY ingestion_status;

-- 4. Quarantine failure code breakdown (Expected: CONFLICTING_RECORD=3, INVALID_AMOUNT=3, MALFORMED_DATE=5, MISSING_IDENTIFIER=6)
SELECT failure_code, COUNT(*) AS row_count
FROM quarantine_records
GROUP BY failure_code
ORDER BY failure_code;

-- 5. Reconciliation tables should be empty until POST /api/v1/reconciliation/run is triggered
SELECT 'reconciliation_runs' AS table_name, COUNT(*) AS row_count FROM reconciliation_runs
UNION ALL
SELECT 'exceptions', COUNT(*) FROM exceptions
UNION ALL
SELECT 'financial_impacts', COUNT(*) FROM financial_impacts
UNION ALL
SELECT 'audit_logs', COUNT(*) FROM audit_logs;
