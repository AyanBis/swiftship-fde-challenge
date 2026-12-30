-- =============================================================================
-- SWIFTSHIP PostgreSQL Schema (Supabase SQL Editor Ready)
-- Generated from Alembic migrations: ff31dad23d37 -> 82114175e8b5 -> 32f984b4cea4 (head)
-- Includes all 12 domain tables + alembic_version
-- =============================================================================

BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> ff31dad23d37

CREATE TABLE audit_logs (
    entity_type VARCHAR(64) NOT NULL, 
    entity_id VARCHAR(128) NOT NULL, 
    action VARCHAR(64) NOT NULL, 
    actor VARCHAR(128) NOT NULL, 
    previous_state JSONB, 
    new_state JSONB, 
    metadata_json JSONB NOT NULL, 
    occurred_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_audit_logs PRIMARY KEY (id)
);

CREATE INDEX ix_audit_logs_action ON audit_logs (action);

CREATE INDEX ix_audit_logs_entity ON audit_logs (entity_type, entity_id);

CREATE INDEX ix_audit_logs_occurred_at ON audit_logs (occurred_at);

CREATE TABLE carrier_policies (
    carrier_code VARCHAR(32) NOT NULL, 
    customer_tier VARCHAR(32) NOT NULL, 
    service_level VARCHAR(32) NOT NULL, 
    currency VARCHAR(3) NOT NULL, 
    base_rate NUMERIC(14, 4) NOT NULL, 
    rate_per_kg NUMERIC(14, 4) NOT NULL, 
    fuel_surcharge_pct NUMERIC(6, 4) NOT NULL, 
    invoice_tolerance_abs NUMERIC(14, 4) NOT NULL, 
    invoice_tolerance_pct NUMERIC(6, 4) NOT NULL, 
    sla_delivery_hours INTEGER NOT NULL, 
    sla_penalty_amount NUMERIC(14, 4) NOT NULL, 
    is_illustrative_demo BOOLEAN NOT NULL, 
    effective_from TIMESTAMP WITH TIME ZONE NOT NULL, 
    effective_to TIMESTAMP WITH TIME ZONE, 
    notes TEXT, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_carrier_policies PRIMARY KEY (id), 
    CONSTRAINT ck_carrier_policies_valid_customer_tier CHECK (customer_tier IN ('ENTERPRISE', 'STANDARD')), 
    CONSTRAINT ck_carrier_policies_non_negative_base_rate CHECK (base_rate >= 0), 
    CONSTRAINT ck_carrier_policies_positive_sla_hours CHECK (sla_delivery_hours > 0), 
    CONSTRAINT uq_carrier_policies_scope_effective UNIQUE (carrier_code, customer_tier, service_level, effective_from)
);

CREATE INDEX ix_carrier_policies_lookup ON carrier_policies (carrier_code, customer_tier, service_level);

CREATE TABLE ingestion_batches (
    batch_key VARCHAR(128) NOT NULL, 
    source_system VARCHAR(64) NOT NULL, 
    file_name VARCHAR(255) NOT NULL, 
    file_sha256 VARCHAR(64) NOT NULL, 
    blob_url TEXT, 
    status VARCHAR(32) NOT NULL, 
    total_records INTEGER NOT NULL, 
    valid_records INTEGER NOT NULL, 
    duplicate_records INTEGER NOT NULL, 
    quarantined_records INTEGER NOT NULL, 
    metadata_json JSONB NOT NULL, 
    started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    completed_at TIMESTAMP WITH TIME ZONE, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_ingestion_batches PRIMARY KEY (id), 
    CONSTRAINT ck_ingestion_batches_valid_source_system CHECK (source_system IN ('ERP_ORDERS', 'CARRIER_TRACKING', 'CARRIER_BILLING')), 
    CONSTRAINT ck_ingestion_batches_valid_batch_status CHECK (status IN ('PENDING', 'COMPLETED', 'COMPLETED_WITH_ERRORS', 'FAILED')), 
    CONSTRAINT uq_ingestion_batches_batch_key UNIQUE (batch_key)
);

CREATE INDEX ix_ingestion_batches_file_sha256 ON ingestion_batches (file_sha256);

CREATE INDEX ix_ingestion_batches_source_system ON ingestion_batches (source_system);

CREATE INDEX ix_ingestion_batches_status ON ingestion_batches (status);

CREATE TABLE raw_records (
    batch_id UUID NOT NULL, 
    source_system VARCHAR(64) NOT NULL, 
    source_record_id VARCHAR(128), 
    record_index INTEGER NOT NULL, 
    payload_hash VARCHAR(64) NOT NULL, 
    raw_payload JSONB NOT NULL, 
    ingestion_status VARCHAR(32) NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_raw_records PRIMARY KEY (id), 
    CONSTRAINT ck_raw_records_valid_ingestion_status CHECK (ingestion_status IN ('ACCEPTED', 'DUPLICATE', 'QUARANTINED', 'CONFLICT')), 
    CONSTRAINT fk_raw_records_batch_id_ingestion_batches FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id) ON DELETE CASCADE, 
    CONSTRAINT uq_raw_records_batch_index UNIQUE (batch_id, record_index)
);

CREATE INDEX ix_raw_records_batch_id ON raw_records (batch_id);

CREATE INDEX ix_raw_records_ingestion_status ON raw_records (ingestion_status);

CREATE INDEX ix_raw_records_payload_hash ON raw_records (payload_hash);

CREATE INDEX ix_raw_records_source_record_id ON raw_records (source_record_id);

CREATE TABLE orders (
    raw_record_id UUID NOT NULL, 
    source_order_id VARCHAR(64) NOT NULL, 
    tracking_number VARCHAR(64), 
    carrier_code VARCHAR(32) NOT NULL, 
    customer_id VARCHAR(64) NOT NULL, 
    customer_tier VARCHAR(32) NOT NULL, 
    service_level VARCHAR(32) NOT NULL, 
    order_status VARCHAR(32) NOT NULL, 
    origin_code VARCHAR(16) NOT NULL, 
    destination_code VARCHAR(16) NOT NULL, 
    weight_kg NUMERIC(10, 3) NOT NULL, 
    expected_shipping_cost NUMERIC(14, 4) NOT NULL, 
    currency VARCHAR(3) NOT NULL, 
    promised_delivery_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    shipped_at TIMESTAMP WITH TIME ZONE, 
    delivered_at TIMESTAMP WITH TIME ZONE, 
    source_updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_orders PRIMARY KEY (id), 
    CONSTRAINT ck_orders_valid_order_customer_tier CHECK (customer_tier IN ('ENTERPRISE', 'STANDARD')), 
    CONSTRAINT ck_orders_valid_order_status CHECK (order_status IN ('CREATED', 'DISPATCHED', 'DELIVERED', 'CANCELLED')), 
    CONSTRAINT ck_orders_non_negative_expected_cost CHECK (expected_shipping_cost >= 0), 
    CONSTRAINT ck_orders_positive_weight_kg CHECK (weight_kg > 0), 
    CONSTRAINT fk_orders_raw_record_id_raw_records FOREIGN KEY(raw_record_id) REFERENCES raw_records (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_orders_source_order_id UNIQUE (source_order_id), 
    CONSTRAINT uq_orders_tracking_number UNIQUE (tracking_number)
);

CREATE INDEX ix_orders_carrier_code ON orders (carrier_code);

CREATE INDEX ix_orders_customer_tier ON orders (customer_tier);

CREATE INDEX ix_orders_order_status ON orders (order_status);

CREATE INDEX ix_orders_promised_delivery_at ON orders (promised_delivery_at);

CREATE TABLE quarantine_records (
    batch_id UUID NOT NULL, 
    raw_record_id UUID NOT NULL, 
    source_system VARCHAR(64) NOT NULL, 
    source_record_id VARCHAR(128), 
    failure_code VARCHAR(64) NOT NULL, 
    failure_reason TEXT NOT NULL, 
    raw_payload JSONB NOT NULL, 
    resolution_status VARCHAR(32) NOT NULL, 
    resolved_at TIMESTAMP WITH TIME ZONE, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_quarantine_records PRIMARY KEY (id), 
    CONSTRAINT ck_quarantine_records_valid_resolution_status CHECK (resolution_status IN ('OPEN', 'REPROCESSED', 'DISMISSED')), 
    CONSTRAINT fk_quarantine_records_batch_id_ingestion_batches FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id) ON DELETE CASCADE, 
    CONSTRAINT fk_quarantine_records_raw_record_id_raw_records FOREIGN KEY(raw_record_id) REFERENCES raw_records (id) ON DELETE CASCADE, 
    CONSTRAINT uq_quarantine_records_raw_record_id UNIQUE (raw_record_id)
);

CREATE INDEX ix_quarantine_records_batch_id ON quarantine_records (batch_id);

CREATE INDEX ix_quarantine_records_failure_code ON quarantine_records (failure_code);

CREATE INDEX ix_quarantine_records_resolution_status ON quarantine_records (resolution_status);

CREATE TABLE invoices (
    raw_record_id UUID NOT NULL, 
    order_id UUID, 
    carrier_code VARCHAR(32) NOT NULL, 
    source_invoice_id VARCHAR(128) NOT NULL, 
    invoice_number VARCHAR(64) NOT NULL, 
    tracking_number VARCHAR(64) NOT NULL, 
    source_order_id VARCHAR(64), 
    billed_amount NUMERIC(14, 4) NOT NULL, 
    base_charge NUMERIC(14, 4) NOT NULL, 
    fuel_surcharge NUMERIC(14, 4) NOT NULL, 
    accessorial_charge NUMERIC(14, 4) NOT NULL, 
    currency VARCHAR(3) NOT NULL, 
    invoice_date TIMESTAMP WITH TIME ZONE NOT NULL, 
    due_date TIMESTAMP WITH TIME ZONE, 
    billing_status VARCHAR(32) NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_invoices PRIMARY KEY (id), 
    CONSTRAINT ck_invoices_valid_billing_status CHECK (billing_status IN ('PENDING', 'MATCHED', 'DISPUTED', 'APPROVED', 'VOID')), 
    CONSTRAINT ck_invoices_non_negative_billed_amount CHECK (billed_amount >= 0), 
    CONSTRAINT fk_invoices_order_id_orders FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE SET NULL, 
    CONSTRAINT fk_invoices_raw_record_id_raw_records FOREIGN KEY(raw_record_id) REFERENCES raw_records (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_invoices_carrier_source_invoice UNIQUE (carrier_code, source_invoice_id)
);

CREATE INDEX ix_invoices_billing_status ON invoices (billing_status);

CREATE INDEX ix_invoices_invoice_number ON invoices (invoice_number);

CREATE INDEX ix_invoices_order_id ON invoices (order_id);

CREATE INDEX ix_invoices_tracking_number ON invoices (tracking_number);

CREATE TABLE tracking_events (
    raw_record_id UUID NOT NULL, 
    order_id UUID, 
    carrier_code VARCHAR(32) NOT NULL, 
    source_event_id VARCHAR(128) NOT NULL, 
    tracking_number VARCHAR(64) NOT NULL, 
    event_type VARCHAR(32) NOT NULL, 
    event_timestamp TIMESTAMP WITH TIME ZONE NOT NULL, 
    received_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    location_code VARCHAR(32), 
    is_late_arrival BOOLEAN NOT NULL, 
    is_out_of_order BOOLEAN NOT NULL, 
    metadata_json JSONB NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_tracking_events PRIMARY KEY (id), 
    CONSTRAINT fk_tracking_events_order_id_orders FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE SET NULL, 
    CONSTRAINT fk_tracking_events_raw_record_id_raw_records FOREIGN KEY(raw_record_id) REFERENCES raw_records (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_tracking_events_carrier_source_event UNIQUE (carrier_code, source_event_id)
);

CREATE INDEX ix_tracking_events_event_timestamp ON tracking_events (event_timestamp);

CREATE INDEX ix_tracking_events_order_id ON tracking_events (order_id);

CREATE INDEX ix_tracking_events_tracking_number ON tracking_events (tracking_number);

CREATE TABLE exceptions (
    exception_key VARCHAR(160) NOT NULL, 
    exception_code VARCHAR(64) NOT NULL, 
    severity VARCHAR(16) NOT NULL, 
    status VARCHAR(32) NOT NULL, 
    order_id UUID, 
    invoice_id UUID, 
    tracking_event_id UUID, 
    policy_id UUID, 
    summary TEXT NOT NULL, 
    evidence_json JSONB NOT NULL, 
    detected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    resolved_at TIMESTAMP WITH TIME ZONE, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_exceptions PRIMARY KEY (id), 
    CONSTRAINT ck_exceptions_valid_exception_severity CHECK (severity IN ('CRITICAL', 'HIGH', 'MEDIUM', 'LOW')), 
    CONSTRAINT ck_exceptions_valid_exception_status CHECK (status IN ('OPEN', 'IN_REVIEW', 'DISPUTED', 'RESOLVED', 'DISMISSED')), 
    CONSTRAINT fk_exceptions_invoice_id_invoices FOREIGN KEY(invoice_id) REFERENCES invoices (id) ON DELETE SET NULL, 
    CONSTRAINT fk_exceptions_order_id_orders FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE SET NULL, 
    CONSTRAINT fk_exceptions_policy_id_carrier_policies FOREIGN KEY(policy_id) REFERENCES carrier_policies (id) ON DELETE SET NULL, 
    CONSTRAINT fk_exceptions_tracking_event_id_tracking_events FOREIGN KEY(tracking_event_id) REFERENCES tracking_events (id) ON DELETE SET NULL, 
    CONSTRAINT uq_exceptions_exception_key UNIQUE (exception_key)
);

CREATE INDEX ix_exceptions_exception_code ON exceptions (exception_code);

CREATE INDEX ix_exceptions_invoice_id ON exceptions (invoice_id);

CREATE INDEX ix_exceptions_order_id ON exceptions (order_id);

CREATE INDEX ix_exceptions_severity ON exceptions (severity);

CREATE INDEX ix_exceptions_status ON exceptions (status);

CREATE TABLE financial_impacts (
    impact_key VARCHAR(160) NOT NULL, 
    exception_id UUID NOT NULL, 
    order_id UUID, 
    invoice_id UUID, 
    policy_id UUID, 
    impact_type VARCHAR(32) NOT NULL, 
    currency VARCHAR(3) NOT NULL, 
    expected_amount NUMERIC(14, 4) NOT NULL, 
    actual_amount NUMERIC(14, 4) NOT NULL, 
    exposure_amount NUMERIC(14, 4) NOT NULL, 
    settlement_status VARCHAR(32) NOT NULL, 
    calculation_notes TEXT NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_financial_impacts PRIMARY KEY (id), 
    CONSTRAINT ck_financial_impacts_valid_impact_type CHECK (impact_type IN ('OVERCHARGE_EXPOSURE', 'SLA_PENALTY_EXPOSURE', 'INVALID_BILLING_EXPOSURE', 'POTENTIAL_RECOVERY')), 
    CONSTRAINT ck_financial_impacts_valid_settlement_status CHECK (settlement_status IN ('UNSETTLED', 'DISPUTED', 'RECOVERED', 'WRITTEN_OFF')), 
    CONSTRAINT fk_financial_impacts_exception_id_exceptions FOREIGN KEY(exception_id) REFERENCES exceptions (id) ON DELETE CASCADE, 
    CONSTRAINT fk_financial_impacts_invoice_id_invoices FOREIGN KEY(invoice_id) REFERENCES invoices (id) ON DELETE SET NULL, 
    CONSTRAINT fk_financial_impacts_order_id_orders FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE SET NULL, 
    CONSTRAINT fk_financial_impacts_policy_id_carrier_policies FOREIGN KEY(policy_id) REFERENCES carrier_policies (id) ON DELETE SET NULL, 
    CONSTRAINT uq_financial_impacts_impact_key UNIQUE (impact_key)
);

CREATE INDEX ix_financial_impacts_exception_id ON financial_impacts (exception_id);

CREATE INDEX ix_financial_impacts_impact_type ON financial_impacts (impact_type);

CREATE INDEX ix_financial_impacts_settlement_status ON financial_impacts (settlement_status);

INSERT INTO alembic_version (version_num) VALUES ('ff31dad23d37') RETURNING alembic_version.version_num;

-- Running upgrade ff31dad23d37 -> 82114175e8b5

CREATE TABLE fx_rates (
    base_currency VARCHAR(3) NOT NULL, 
    quote_currency VARCHAR(3) NOT NULL, 
    rate_to_usd NUMERIC(14, 6) NOT NULL, 
    effective_date TIMESTAMP WITH TIME ZONE NOT NULL, 
    source VARCHAR(64) NOT NULL, 
    is_illustrative_demo BOOLEAN NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_fx_rates PRIMARY KEY (id), 
    CONSTRAINT ck_fx_rates_positive_fx_rate CHECK (rate_to_usd > 0), 
    CONSTRAINT uq_fx_rates_pair_effective UNIQUE (base_currency, quote_currency, effective_date)
);

CREATE INDEX ix_fx_rates_base_currency ON fx_rates (base_currency);

ALTER TABLE ingestion_batches ADD COLUMN file_format VARCHAR(16) DEFAULT 'JSON' NOT NULL;

ALTER TABLE ingestion_batches ADD COLUMN file_size_bytes INTEGER DEFAULT '0' NOT NULL;

ALTER TABLE ingestion_batches ADD COLUMN processed_records INTEGER DEFAULT '0' NOT NULL;

ALTER TABLE ingestion_batches ADD COLUMN failed_records INTEGER DEFAULT '0' NOT NULL;

ALTER TABLE ingestion_batches ADD COLUMN processing_duration_ms INTEGER;

ALTER TABLE ingestion_batches ADD COLUMN error_summary TEXT;

ALTER TABLE invoices ADD COLUMN original_currency VARCHAR(3) DEFAULT 'USD' NOT NULL;

ALTER TABLE invoices ADD COLUMN original_billed_amount NUMERIC(14, 4) DEFAULT '0.0000' NOT NULL;

ALTER TABLE invoices ADD COLUMN fx_rate_used NUMERIC(14, 6) DEFAULT '1.000000' NOT NULL;

ALTER TABLE invoices ADD COLUMN fx_effective_date TIMESTAMP WITH TIME ZONE;

ALTER TABLE invoices ADD COLUMN fx_source VARCHAR(64);

ALTER TABLE orders ADD COLUMN original_currency VARCHAR(3) DEFAULT 'USD' NOT NULL;

ALTER TABLE orders ADD COLUMN original_expected_cost NUMERIC(14, 4) DEFAULT '0.0000' NOT NULL;

ALTER TABLE orders ADD COLUMN fx_rate_used NUMERIC(14, 6) DEFAULT '1.000000' NOT NULL;

ALTER TABLE orders ADD COLUMN fx_effective_date TIMESTAMP WITH TIME ZONE;

ALTER TABLE orders ADD COLUMN fx_source VARCHAR(64);

ALTER TABLE quarantine_records ADD COLUMN validation_stage VARCHAR(64) DEFAULT 'SCHEMA_VALIDATION' NOT NULL;

ALTER TABLE quarantine_records ADD COLUMN errors_json JSONB DEFAULT '[]' NOT NULL;

UPDATE orders SET original_expected_cost = expected_shipping_cost, original_currency = currency;

UPDATE invoices SET original_billed_amount = billed_amount, original_currency = currency;

UPDATE alembic_version SET version_num='82114175e8b5' WHERE alembic_version.version_num = 'ff31dad23d37';

-- Running upgrade 82114175e8b5 -> 32f984b4cea4

CREATE TABLE reconciliation_runs (
    status VARCHAR(32) NOT NULL, 
    reference_time TIMESTAMP WITH TIME ZONE NOT NULL, 
    batch_id UUID, 
    orders_evaluated INTEGER NOT NULL, 
    invoices_evaluated INTEGER NOT NULL, 
    tracking_events_evaluated INTEGER NOT NULL, 
    exceptions_created INTEGER NOT NULL, 
    exceptions_existing INTEGER NOT NULL, 
    total_exposure_usd NUMERIC(14, 4) NOT NULL, 
    processing_duration_ms INTEGER, 
    summary_json JSONB NOT NULL, 
    error_message TEXT, 
    started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    completed_at TIMESTAMP WITH TIME ZONE, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_reconciliation_runs PRIMARY KEY (id), 
    CONSTRAINT ck_reconciliation_runs_valid_reconciliation_run_status CHECK (status IN ('RUNNING', 'COMPLETED', 'COMPLETED_WITH_ERRORS', 'FAILED')), 
    CONSTRAINT fk_reconciliation_runs_batch_id_ingestion_batches FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id) ON DELETE SET NULL
);

CREATE INDEX ix_reconciliation_runs_started_at ON reconciliation_runs (started_at);

CREATE INDEX ix_reconciliation_runs_status ON reconciliation_runs (status);

ALTER TABLE exceptions ADD COLUMN exception_category VARCHAR(32) NOT NULL;

ALTER TABLE exceptions ADD COLUMN carrier_code VARCHAR(32);

ALTER TABLE exceptions ADD COLUMN customer_tier VARCHAR(32);

ALTER TABLE exceptions ADD COLUMN reconciliation_run_id UUID;

CREATE INDEX ix_exceptions_carrier_code ON exceptions (carrier_code);

CREATE INDEX ix_exceptions_exception_category ON exceptions (exception_category);

ALTER TABLE exceptions ADD CONSTRAINT fk_exceptions_reconciliation_run_id_reconciliation_runs FOREIGN KEY(reconciliation_run_id) REFERENCES reconciliation_runs (id) ON DELETE SET NULL;

ALTER TABLE exceptions DROP CONSTRAINT ck_exceptions_valid_exception_status;

ALTER TABLE exceptions ADD CONSTRAINT ck_exceptions_valid_exception_status CHECK (status IN ('OPEN', 'INVESTIGATING', 'DISPUTE_READY', 'RESOLVED', 'ESCALATED', 'IN_REVIEW', 'DISPUTED', 'DISMISSED'));

ALTER TABLE exceptions ADD CONSTRAINT ck_exceptions_valid_exception_category CHECK (exception_category IN ('SLA_BREACH', 'BILLING_OVERCHARGE', 'STALLED_SHIPMENT', 'ORPHAN_OR_CONFLICT'));

ALTER TABLE financial_impacts DROP CONSTRAINT ck_financial_impacts_valid_impact_type;

ALTER TABLE financial_impacts ADD CONSTRAINT ck_financial_impacts_valid_impact_type CHECK (impact_type IN ('OVERCHARGE_EXPOSURE', 'SLA_PENALTY_EXPOSURE', 'INVALID_BILLING_EXPOSURE', 'DUPLICATE_BILLING_EXPOSURE', 'POTENTIAL_RECOVERY'));

UPDATE alembic_version SET version_num='32f984b4cea4' WHERE alembic_version.version_num = '82114175e8b5';

COMMIT;

