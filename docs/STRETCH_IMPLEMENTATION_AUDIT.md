# SWIFTSHIP — Stretch Implementation Pre-Implementation Audit

**Audit Date:** 2026-12-31  
**Source of Truth:** `AntBox_Forward_Deployed_Engineer_Assignment.pdf` (Page 3 — Stretch, up to 30 marks total)  
**Target Branch:** `feat/release-3-enterprise-experience`

---

## 1. Requirement-to-Code Evidence Matrix

| Stretch Item | Assignment Requirement | Existing Code / DB Support | Current Status | Implementation Plan |
|---|---|---|---|---|
| **A. Edit & Replay Quarantined Record** | Edit a quarantined record in the UI and replay it into the pipeline without overwriting canonical records or creating duplicates | `QuarantineRecord` (`resolution_status IN ('OPEN','REPROCESSED','DISMISSED')`, `resolved_at`, `raw_payload`) + `ingest_source_bytes` + `AuditLog` exist | **PARTIAL** (Backend model & ingestion exist; no replay endpoint or UI editor) | Add `POST /api/v1/ingestion/quarantine/{id}/replay` (auth + audit logged + confirmation) and structured editor/replay UI in `/data-quality` |
| **B. Simulate Dirty Feed** | "Simulate dirty feed" button pushing messy records live, including an ERP batch with a renamed column | `ingest_source_bytes`, `detect_data_contract_drift`, and `run_reconciliation` exist | **MISSING** | Add `POST /api/v1/ingestion/simulate-dirty-feed` + safe `SIM-` cleanup endpoint, and dedicated Simulation Studio UI in `/ingestion` |
| **C. Grounded LLM Diagnosis** | LLM-written diagnosis with grounding check, and deterministic template fallback if API fails | `get_reconciliation_exception` evidence + `validate_email_grounding.py` pattern exist | **MISSING** | Add `backend/app/reconciliation/diagnosis.py` (optional server-side LLM + strict grounding validator + template fallback), `POST /api/v1/reconciliation/exceptions/{id}/diagnose`, and Diagnosis card in `ExceptionDetailPanel` |
| **D. Operator Actions & Audit Log** | Approve Dispute, Mark Resolved, and Escalate buttons saved to an audit log | `transition_exception_status` (`DISPUTE_READY`, `RESOLVED`, `ESCALATED`), `PATCH .../status`, and `AuditLog` exist | **PARTIAL** (Backend lifecycle & audit exist; UI uses raw enum buttons without confirmation/reason dialog or inline case audit history) | Add `entity_id` filter on `/audit-logs`, upgrade `ExceptionDetailPanel` with **Approve Dispute**, **Mark Resolved**, **Escalate** + confirmation/reason prompt + inline **Action History** |
| **E. Customer Walkthrough Video** | 2–3 minute customer walkthrough video linked in README | `docs/DEMO_AND_TECHNICAL_QA.md` exists (5–7 min script) | **PARTIAL** (No 2–3 min recording storyboard `FINAL_DEMO_SCRIPT.md`) | Create `docs/FINAL_DEMO_SCRIPT.md` with 2–3 min storyboard; record MP4 if local tooling permits, otherwise document ready-to-record script honestly |

---

## 2. Schema & Production Safety Check
- `QuarantineRecord`, `AuditLog`, `IngestionBatch`, and `ReconciliationException` already contain every column and constraint needed (`resolution_status`, `resolved_at`, `previous_state`, `new_state`, `metadata_json`), so **zero Alembic schema migrations are required**, keeping production Supabase 100% compatible.
