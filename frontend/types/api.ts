export interface ApiErrorDetail {
  code: string;
  message: string;
  details?: unknown;
  request_id?: string | null;
}

export interface ApiErrorEnvelope {
  error: ApiErrorDetail;
}

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface DatabaseHealthResponse {
  status: "ok" | "unconfigured" | "error";
  database: "connected" | "unconfigured" | "unreachable";
  pool_mode: string;
  detail: string;
  timestamp: string;
}

export type SourceSystemType =
  | "ERP_ORDERS"
  | "CARRIER_TRACKING"
  | "CARRIER_BILLING";

export interface IngestionBatchSummary {
  id: string;
  batch_key: string;
  source_system: SourceSystemType;
  file_name: string;
  file_sha256: string;
  file_format: string;
  file_size_bytes: number;
  blob_url: string | null;
  status: "PENDING" | "COMPLETED" | "COMPLETED_WITH_ERRORS" | "FAILED";
  total_records: number;
  processed_records: number;
  valid_records: number;
  duplicate_records: number;
  quarantined_records: number;
  failed_records: number;
  processing_duration_ms: number | null;
  error_summary: string | null;
  metadata_json: Record<string, unknown>;
  started_at: string;
  completed_at: string | null;
}

export interface IngestionUploadResponse {
  is_duplicate_batch: boolean;
  message: string;
  batch: IngestionBatchSummary;
}

export interface PaginatedBatchesResponse {
  total: number;
  limit: number;
  offset: number;
  items: IngestionBatchSummary[];
}

export interface RawRecordItem {
  id: string;
  batch_id: string;
  source_system: SourceSystemType;
  source_record_id: string | null;
  record_index: number;
  payload_hash: string;
  ingestion_status: "ACCEPTED" | "DUPLICATE" | "QUARANTINED" | "CONFLICT";
  raw_payload: Record<string, unknown>;
  created_at: string;
}

export interface PaginatedBatchRecordsResponse {
  batch_id: string;
  total: number;
  limit: number;
  offset: number;
  items: RawRecordItem[];
}

export interface QuarantineRecordItem {
  id: string;
  batch_id: string;
  raw_record_id: string;
  source_system: SourceSystemType;
  source_record_id: string | null;
  validation_stage: string;
  failure_code: string;
  failure_reason: string;
  errors_json: Array<Record<string, unknown>>;
  raw_payload: Record<string, unknown>;
  resolution_status: "OPEN" | "REPROCESSED" | "DISMISSED";
  resolved_at: string | null;
  created_at: string;
}

export interface PaginatedQuarantineResponse {
  total: number;
  limit: number;
  offset: number;
  items: QuarantineRecordItem[];
}

export interface IngestionHealthResponse {
  status: "ok";
  supported_sources: SourceSystemType[];
  supported_formats: string[];
  supported_currencies: string[];
  total_batches: number;
  total_quarantined_open: number;
  timestamp: string;
}

export type ExceptionCategory =
  | "SLA_BREACH"
  | "BILLING_OVERCHARGE"
  | "STALLED_SHIPMENT"
  | "ORPHAN_OR_CONFLICT";

export type ExceptionStatus =
  | "OPEN"
  | "INVESTIGATING"
  | "DISPUTE_READY"
  | "RESOLVED"
  | "ESCALATED";

export interface ReconciliationRunItem {
  id: string;
  status: "RUNNING" | "COMPLETED" | "COMPLETED_WITH_ERRORS" | "FAILED";
  reference_time: string;
  batch_id: string | null;
  orders_evaluated: number;
  invoices_evaluated: number;
  tracking_events_evaluated: number;
  exceptions_created: number;
  exceptions_existing: number;
  total_exposure_usd: string;
  processing_duration_ms: number | null;
  summary_json: Record<string, unknown>;
  started_at: string;
  completed_at: string | null;
}

export interface TopActionRecommendation {
  rank: number;
  action_category: string;
  recommended_fix: string;
  value_type: "POTENTIAL_RECOVERY" | "FUTURE_SAVINGS";
  carriers: string[];
  affected_records: number;
  amount_usd: string;
  calculation_explanation: string;
}

export interface ReconciliationSummaryResponse {
  currency: string;
  total_orders: number;
  total_exceptions: number;
  sla_breach_count: number;
  sla_breach_rate_pct: string;
  overcharges_count: number;
  quarantined_open: number;
  total_exposure_usd: string;
  observation_window?: {
    start_at: string | null;
    end_at: string | null;
    window_days: number;
    is_full_month: boolean;
  };
  financial_distinction?: {
    potential_ap_recovery_usd: string;
    sla_penalty_exposure_usd: string;
    non_financial_operational_risk_count: number;
    note: string;
  };
  by_category: Array<{
    category: string;
    exception_count: number;
    exposure_usd: string;
  }>;
  by_carrier: Array<{
    carrier_code: string;
    exception_count: number;
    exposure_usd: string;
  }>;
  by_customer_tier: Array<{
    customer_tier: string;
    exception_count: number;
    exposure_usd: string;
  }>;
  by_impact_type: Record<string, string>;
  top_three_actions: TopActionRecommendation[];
}

export interface FinancialImpactItem {
  id: string;
  impact_key: string;
  impact_type: string;
  currency: string;
  expected_amount: string;
  actual_amount: string;
  exposure_amount: string;
  settlement_status: string;
  calculation_notes: string;
}

export interface ExceptionListItem {
  id: string;
  exception_key: string;
  exception_category: ExceptionCategory;
  exception_code: string;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
  status: ExceptionStatus;
  carrier_code: string | null;
  customer_tier: string | null;
  order_id: string | null;
  invoice_id: string | null;
  tracking_event_id: string | null;
  summary: string;
  evidence_json: Record<string, unknown>;
  detected_at: string;
  resolved_at: string | null;
  financial_impacts: FinancialImpactItem[];
}

export interface PaginatedExceptionsResponse {
  total: number;
  limit: number;
  offset: number;
  items: ExceptionListItem[];
}

export interface ExceptionDetailResponse extends ExceptionListItem {
  order_snapshot: Record<string, unknown> | null;
  invoice_snapshots: Array<Record<string, unknown>>;
  tracking_snapshots: Array<Record<string, unknown>>;
  policy_snapshot: Record<string, unknown> | null;
  why_raised?: string;
  recommended_action?: string;
}

export interface ControlTowerResponse {
  reference_time: string;
  feeds: Array<{
    source_system: string;
    status: string;
    last_ingested_at: string | null;
    hours_since_last: number | null;
    is_stale: boolean;
  }>;
  stale_feeds: string[];
  total_source_rows: number;
  total_quarantined_rows: number;
  quarantine_rate_pct: string;
  open_critical_high_exceptions: number;
  cumulative_identified_exposure_usd?: string;
  outstanding_unresolved_exposure_usd?: string;
  resolved_exposure_usd?: string;
  current_exposure_usd: string;
}

export interface DataDriftResponse {
  total_drift_signals: number;
  findings: Array<Record<string, unknown>>;
}

export interface PaginatedRunsResponse {
  total: number;
  limit: number;
  offset: number;
  items: ReconciliationRunItem[];
}

export interface AuditLogItem {
  id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  actor: string;
  previous_state: Record<string, unknown> | null;
  new_state: Record<string, unknown> | null;
  metadata_json: Record<string, unknown>;
  occurred_at: string;
}

export interface PaginatedAuditLogsResponse {
  total: number;
  limit: number;
  offset: number;
  items: AuditLogItem[];
}

export interface QuarantineReplayResponse {
  quarantine_id: string;
  replay_status: "REPROCESSED" | "FAILED";
  resolution_status: string;
  replay_batch_id: string;
  outcome_status: string;
  message: string;
}

export interface SimulationFeedResult {
  label: string;
  source_system: string;
  status: string;
  batch_id: string | null;
  total_records: number;
  valid_records: number;
  duplicate_records: number;
  quarantined_records: number;
  detail: string;
}

export interface SimulateDirtyFeedResponse {
  simulation_tag: string;
  feeds: SimulationFeedResult[];
  reconciliation_run_id: string | null;
  exceptions_created: number;
  message: string;
}

export interface SimulationCleanupResponse {
  deleted_batches: number;
  deleted_orders: number;
  deleted_tracking_events: number;
  deleted_invoices: number;
  deleted_exceptions: number;
  message: string;
}

export interface ExceptionDiagnosisResponse {
  exception_id: string;
  root_cause: string;
  evidence_references: string[];
  relevant_timestamps: string[];
  expected_vs_actual_usd: Record<string, string>;
  financial_impact_usd: string;
  recommended_next_action: string;
  confidence: "HIGH" | "MEDIUM" | "LOW";
  missing_evidence: string[];
  source: "llm" | "deterministic_fallback";
  grounding_verified: boolean;
  fallback_reason: string | null;
  authority_note: string;
}
