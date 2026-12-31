# SWIFTSHIP — Stretch Test Results

**Date:** 2026-12-31  
**Branch:** `feat/release-3-enterprise-experience`

## 1. Backend Pytest (`68 passed, 4 warnings in 40.66s`)
- **All 64 existing tests:** `PASS`
- **4 new Stretch tests (`backend/tests/test_stretch_features.py`):**
  1. `test_stretch_a_quarantine_edit_and_replay_with_conflict_and_auth`: Verified `401` unauthenticated, `400` without `confirm=true`, `200 REPROCESSED` with `raw_payload` preserved, `409 ALREADY_REPROCESSED` duplicate replay block, and `FAILED` conflict replay without overwriting canonical orders.
  2. `test_stretch_b_simulate_dirty_feed_and_safe_cleanup`: Verified `401` unauthenticated, `200` simulation across 4 feeds (including renamed-column `carrier_name` ERP schema drift), and `DELETE` cleanup restoring exact `100` orders / `48` exceptions baseline.
  3. `test_stretch_c_grounded_llm_diagnosis_and_all_fallbacks`: Verified live `/diagnose` endpoint, valid grounded LLM output, fabricated ID rejection -> fallback, mismatched monetary value rejection -> fallback, invalid JSON structure -> fallback, `TimeoutError` -> fallback, and missing-evidence orphan reporting.
  4. `test_stretch_d_operator_actions_and_case_audit_history`: Verified `DISPUTE_READY` (`Approve Dispute`), `ESCALATED` (`Escalate`), `RESOLVED` (`Mark Resolved`), `400 INVALID_STATE_TRANSITION` from `RESOLVED -> OPEN`, and `3` persisted `AuditLog` entries queryable by `entity_id`.

## 2. Baseline & Grounding
- `BASELINE_OK`: `48` exceptions, `$1,196.8080` cumulative identified exposure.
- `scripts/validate_email_grounding.py`: `GROUNDING PASSED`.

## 3. Frontend & Browser E2E
- `eslint .`: `PASS` (`0` errors)
- `tsc --noEmit`: `PASS` (`0` errors)
- `vitest run`: `PASS` (`2` files, `4` tests)
- `next build`: `PASS` (`12/12` routes)
- Playwright E2E: `7 passed` (`2.5s`) + Stretch UI browser checks (`STRETCH_A_UI_OK: true`, `STRETCH_B_UI_OK: true`, `STRETCH_C_UI_OK: true`).
