# SWIFTSHIP — Data Dictionary

**Status:** Phase 1 Implemented (`alembic` revision `ff31dad23d37`)  
**Provisional Schema Note:** The original AntBox assignment PDF is not present in `docs/`; this schema is a provisional, production-grade design aligned with SWIFTSHIP's Phase 0 architecture and Phase 1 requirements.

---

## 1. Global Conventions (`app/database/base.py`)

- **Primary Keys**: `UUID` (`pk_<table_name>`)
- **Foreign Keys**: `fk_<table_name>_<column_name>_<referred_table>`
- **Unique Constraints**: `uq_<table_name>_<column_name>`
- **Indexes**: `ix_<column_label>`
- **Timestamps**: `TIMESTAMPTZ` stored in UTC (`created_at`, `updated_at`)
- **Monetary Columns**: `NUMERIC(14, 4)` (never `FLOAT`)

---

## 2. Tables

### `carrier_policies`
Configurable carrier rate, invoice tolerance, and SLA penalty rules (`is_illustrative_demo=true` for demo seeds).
- **PK**: `id` (`UUID`)
- **Unique**: `uq_carrier_policies_scope_effective` (`carrier_code`, `customer_tier`, `service_level`, `effective_from`)
- **Indexes**: `ix_carrier_policies_lookup` (`carrier_code`, `customer_tier`, `service_level`)
- **Columns**: `carrier_code`, `customer_tier` (`ENTERPRISE|STANDARD`), `service_level`, `currency` (`CHAR(3)`), `base_rate` (`NUMERIC(14,4)`), `rate_per_kg` (`NUMERIC(14,4)`), `fuel_surcharge_pct` (`NUMERIC(6,4)`), `invoice_tolerance_abs` (`NUMERIC(14,4)`), `invoice_tolerance_pct` (`NUMERIC(6,4)`), `sla_delivery_hours` (`INTEGER`), `sla_penalty_amount` (`NUMERIC(14,4)`), `is_illustrative_demo` (`BOOLEAN`), `effective_from` (`TIMESTAMPTZ`), `effective_to` (`TIMESTAMPTZ`), `notes` (`TEXT`), `created_at`, `updated_at`.

### `ingestion_batches`
Tracks each idempotent source-file ingestion run.
- **PK**: `id` (`UUID`)
- **Unique**: `batch_key` (`VARCHAR(128)`)
- **Indexes**: `ix_ingestion_batches_source_system`, `ix_ingestion_batches_file_sha256`, `ix_ingestion_batches_status`
- **Columns**: `batch_key`, `source_system` (`ERP_ORDERS|CARRIER_TRACKING|CARRIER_BILLING`), `file_name`, `file_sha256`, `blob_url`, `status` (`PENDING|COMPLETED|COMPLETED_WITH_ERRORS|FAILED`), `total_records`, `valid_records`, `duplicate_records`, `quarantined_records`, `metadata_json` (`JSONB`), `started_at`, `completed_at`, `created_at`, `updated_at`.

### `raw_records`
Immutable verbatim source record preserving full lineage to `ingestion_batches`.
- **PK**: `id` (`UUID`)
- **FK**: `batch_id` -> `ingestion_batches.id` (`ON DELETE CASCADE`)
- **Unique**: `uq_raw_records_batch_index` (`batch_id`, `record_index`)
- **Indexes**: `ix_raw_records_batch_id`, `ix_raw_records_source_record_id`, `ix_raw_records_payload_hash`, `ix_raw_records_ingestion_status`
- **Columns**: `batch_id`, `source_system`, `source_record_id` (nullable), `record_index`, `payload_hash`, `raw_payload` (`JSONB`), `ingestion_status` (`ACCEPTED|DUPLICATE|QUARANTINED|CONFLICT`), `created_at`, `updated_at`.

### `quarantine_records`
Preserves invalid, malformed, or conflicting source records for triage.
- **PK**: `id` (`UUID`)
- **FK**: `batch_id` -> `ingestion_batches.id` (`ON DELETE CASCADE`), `raw_record_id` -> `raw_records.id` (`ON DELETE CASCADE`, `UNIQUE`)
- **Indexes**: `ix_quarantine_records_batch_id`, `ix_quarantine_records_failure_code`, `ix_quarantine_records_resolution_status`
- **Columns**: `batch_id`, `raw_record_id`, `source_system`, `source_record_id`, `failure_code`, `failure_reason`, `raw_payload` (`JSONB`), `resolution_status` (`OPEN|REPROCESSED|DISMISSED`), `resolved_at`, `created_at`, `updated_at`.

### `orders`
Canonical ERP shipment orders.
- **PK**: `id` (`UUID`)
- **FK**: `raw_record_id` -> `raw_records.id` (`ON DELETE RESTRICT`)
- **Unique**: `source_order_id`, `tracking_number`
- **Indexes**: `ix_orders_carrier_code`, `ix_orders_customer_tier`, `ix_orders_order_status`, `ix_orders_promised_delivery_at`
- **Columns**: `raw_record_id`, `source_order_id`, `tracking_number`, `carrier_code`, `customer_id`, `customer_tier`, `service_level`, `order_status` (`CREATED|DISPATCHED|DELIVERED|CANCELLED`), `origin_code`, `destination_code`, `weight_kg` (`NUMERIC(10,3)`), `expected_shipping_cost` (`NUMERIC(14,4)`), `currency`, `promised_delivery_at`, `shipped_at`, `delivered_at`, `source_updated_at`, `created_at`, `updated_at`.

### `tracking_events`
Normalized carrier tracking events with DB-enforced idempotency.
- **PK**: `id` (`UUID`)
- **FK**: `raw_record_id` -> `raw_records.id` (`ON DELETE RESTRICT`), `order_id` -> `orders.id` (`ON DELETE SET NULL`, nullable for orphan events)
- **Unique**: `uq_tracking_events_carrier_source_event` (`carrier_code`, `source_event_id`)
- **Indexes**: `ix_tracking_events_order_id`, `ix_tracking_events_tracking_number`, `ix_tracking_events_event_timestamp`
- **Columns**: `raw_record_id`, `order_id`, `carrier_code`, `source_event_id`, `tracking_number`, `event_type`, `event_timestamp`, `received_at`, `location_code`, `is_late_arrival`, `is_out_of_order`, `metadata_json` (`JSONB`), `created_at`, `updated_at`.

### `invoices`
Normalized carrier billing records with DB-enforced idempotency.
- **PK**: `id` (`UUID`)
- **FK**: `raw_record_id` -> `raw_records.id` (`ON DELETE RESTRICT`), `order_id` -> `orders.id` (`ON DELETE SET NULL`, nullable for orphan invoices)
- **Unique**: `uq_invoices_carrier_source_invoice` (`carrier_code`, `source_invoice_id`)
- **Indexes**: `ix_invoices_order_id`, `ix_invoices_invoice_number`, `ix_invoices_tracking_number`, `ix_invoices_billing_status`
- **Columns**: `raw_record_id`, `order_id`, `carrier_code`, `source_invoice_id`, `invoice_number`, `tracking_number`, `source_order_id`, `billed_amount` (`NUMERIC(14,4)`), `base_charge` (`NUMERIC(14,4)`), `fuel_surcharge` (`NUMERIC(14,4)`), `accessorial_charge` (`NUMERIC(14,4)`), `currency`, `invoice_date`, `due_date`, `billing_status`, `created_at`, `updated_at`.

### `exceptions`
Operational or billing discrepancies detected during reconciliation.
- **PK**: `id` (`UUID`)
- **FK**: `order_id` -> `orders.id`, `invoice_id` -> `invoices.id`, `tracking_event_id` -> `tracking_events.id`, `policy_id` -> `carrier_policies.id` (all `ON DELETE SET NULL`)
- **Unique**: `exception_key` (`VARCHAR(160)`)
- **Indexes**: `ix_exceptions_exception_code`, `ix_exceptions_severity`, `ix_exceptions_status`, `ix_exceptions_order_id`, `ix_exceptions_invoice_id`
- **Columns**: `exception_key`, `exception_code`, `severity` (`CRITICAL|HIGH|MEDIUM|LOW`), `status` (`OPEN|IN_REVIEW|DISPUTED|RESOLVED|DISMISSED`), `order_id`, `invoice_id`, `tracking_event_id`, `policy_id`, `summary`, `evidence_json` (`JSONB`), `detected_at`, `resolved_at`, `created_at`, `updated_at`.

### `financial_impacts`
Exact `Decimal` financial exposure linked to a reconciliation exception.
- **PK**: `id` (`UUID`)
- **FK**: `exception_id` -> `exceptions.id` (`ON DELETE CASCADE`), `order_id`, `invoice_id`, `policy_id` (`ON DELETE SET NULL`)
- **Unique**: `impact_key` (`VARCHAR(160)`)
- **Indexes**: `ix_financial_impacts_exception_id`, `ix_financial_impacts_impact_type`, `ix_financial_impacts_settlement_status`
- **Columns**: `impact_key`, `exception_id`, `order_id`, `invoice_id`, `policy_id`, `impact_type`, `currency`, `expected_amount` (`NUMERIC(14,4)`), `actual_amount` (`NUMERIC(14,4)`), `exposure_amount` (`NUMERIC(14,4)`), `settlement_status`, `calculation_notes`, `created_at`, `updated_at`.

### `audit_logs`
Append-only audit log for ingestion runs, state transitions, and financial adjustments.
- **PK**: `id` (`UUID`)
- **Indexes**: `ix_audit_logs_entity` (`entity_type`, `entity_id`), `ix_audit_logs_action`, `ix_audit_logs_occurred_at`
- **Columns**: `entity_type`, `entity_id`, `action`, `actor`, `previous_state` (`JSONB`), `new_state` (`JSONB`), `metadata_json` (`JSONB`), `occurred_at`, `created_at`, `updated_at`.

---

## 3. Source-to-Canonical Field Mappings

- `erp_orders.json` -> `raw_records` -> `orders` (`source_order_id`, `tracking_number`, `weight_kg`, `expected_shipping_cost`, `promised_delivery_at`, `shipped_at`, `delivered_at`, `source_updated_at`).
- `carrier_tracking.json` -> `raw_records` -> `tracking_events` (`source_event_id`, `carrier_code`, `tracking_number`, `event_type`, `event_timestamp`, `received_at`, `location_code`).
- `carrier_billing.json` -> `raw_records` -> `invoices` (`source_invoice_id`, `invoice_number`, `carrier_code`, `tracking_number`, `source_order_id`, `billed_amount`, `base_charge`, `fuel_surcharge`, `accessorial_charge`, `invoice_date`, `due_date`).
