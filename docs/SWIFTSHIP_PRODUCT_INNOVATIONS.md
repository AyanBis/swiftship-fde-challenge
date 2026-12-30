# SWIFTSHIP — Product Innovations

Implemented within the existing FastAPI + Next.js + PostgreSQL modular monolith (zero extra infrastructure):

1. **Logistics Operations Control Tower** (`backend/app/diagnostics/control_tower.py`, `GET /api/v1/diagnostics/control-tower`, `/dashboard`): Surfaces last successful ingestion per source (`ERP_ORDERS`, `CARRIER_TRACKING`, `CARRIER_BILLING`), stale feed detection (>24h), quarantine rate %, and open Critical/High exposure.
2. **Financial Exposure Intelligence** (`backend/app/reconciliation/intelligence.py`): Separates historical Potential AP Recovery (`$511.8080`) from illustrative SLA Penalty Exposure (`$685.0000`) and non-financial operational risks (`10` records), with explicit observation window metadata (`~9.8 days`).
3. **Evidence-First Investigation** (`GET /api/v1/reconciliation/exceptions/{id}`, `ExceptionDetailPanel`): Surfaces `why_raised`, `recommended_action`, side-by-side ERP order, chronological tracking events, carrier invoices, currency/FX details, and applicable policy.
4. **Deterministic Corrective Action Prioritization** (`intelligence.py`): Ranks corrective actions deterministically by persisted `Decimal` exposure, record count, and value type (`POTENTIAL_RECOVERY` vs. `FUTURE_SAVINGS`).
5. **Data Contract Drift Detection** (`detect_data_contract_drift`, `GET /api/v1/diagnostics/drift`, `/data-quality`): Detects unexpected/renamed columns across batches and aggregates validation/currency/type drift from `quarantine_records`.
