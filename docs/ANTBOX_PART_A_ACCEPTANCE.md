# SWIFTSHIP — Part A Acceptance Report (Messy Data Ingestion)

**Status:** PASS (Verified Locally & on Live Supabase)

- **Volume & Diversity**: `100` valid ERP orders (`105` source rows), `285` valid tracking events (`293` source rows), `99` valid invoices (`109` source rows).
- **Fault Coverage**: Duplicate tracking webhooks (`4`), duplicate billing webhooks (`2`), logical duplicate invoices (`2`), out-of-order tracking (`ORD-10099`), mixed date formats (`MM/DD/YYYY`, `YYYY-MM-DD HH:MM:SS`, RFC 2822), mixed currency/amount formats (`$`, `€`, `EUR`→`USD` via `fx_rates`), missing `carrier_code` (`ORD-NO-CARRIER-01`), orphan tracking (`4`), orphan invoices (`4`).
- **Idempotency & Quarantine**: Repeated file uploads return `is_duplicate_batch=true` without duplicating canonical rows; `17` invalid/conflicting records are preserved in `quarantine_records` with `validation_stage`, `failure_code`, `failure_reason`, `errors_json`, and `raw_payload`.
- **Upload Limit Hardening**: Bounded to `4 MB` / `10,000` rows per upload to fit safely within Vercel Serverless Functions' 4.5 MB limit.
