# SWIFTSHIP — Official Assignment Traceability Matrix

**Source of Truth:** `docs/assignment.pdf` (AntBox KIIT 2028 Batch — Forward Deployed Engineer Take-Home Assignment, 3 pages)  
**Audit Phase:** Phase 1.1 (Database & Synthetic Data Foundation Alignment)

---

## 1. Parts A–D Requirement Traceability Matrix

### Part A — Bring in messy data safely (15 Marks)

| Assignment Requirement | Existing Module / Table | Status | Evidence | Gap / Correction |
| :--- | :--- | :--- | :--- | :--- |
| 50+ ERP orders, 150+ tracking events, 50+ invoices | `backend/app/seed/generator.py`, `data/seed/*.json` | **Met** | 100 valid orders, 285 valid tracking events, 99 valid invoices | None |
| Duplicate tracking webhooks with same event ID | `tracking_events` (`uq_tracking_events_carrier_source_event`), `raw_records` | **Met** | 4 duplicate webhooks stored as `DUPLICATE` in `raw_records`; zero duplicate `tracking_events` | None |
| Out-of-order tracking events | `tracking_events.is_out_of_order`, `generator.py` | **Met** | `ORD-10099` `DELIVERED` event timestamp precedes `IN_TRANSIT` | None |
| Mixed date formats (ERP & billing) | `backend/app/seed/loader.py`, `generator.py` | **Fixed in 1.1** | `_parse_iso_utc` now parses ISO-8601, `MM/DD/YYYY HH:MM:SS`, `YYYY-MM-DD HH:MM:SS`, RFC 2822; `ORD-10010..12` & `CINV-00010` | Added mixed valid date parsing & rows |
| Mixed currency / amount formats | `backend/app/seed/loader.py`, `generator.py` | **Fixed in 1.1** | `_parse_decimal` & `_normalize_currency` handle `"$..."`, `"USD ..."`, lowercase `"usd"` (`ORD-10013`, `CINV-00011..12`) | Added mixed currency/amount parsing & rows |
| Missing carrier codes in ERP export | `backend/app/seed/loader.py`, `generator.py` | **Fixed in 1.1** | `ORD-NO-CARRIER-01` quarantined with `MISSING_IDENTIFIER` | Added explicit `carrier_code` check & seed row |
| Orphan tracking & billing records | `tracking_events.order_id` (nullable), `invoices.order_id` (nullable) | **Met** | 4 orphan tracking events, 4 orphan invoices (`order_id = NULL`) | None |
| Safe to run twice (idempotent batch loading) | `ingestion_batches.batch_key`, `loader.py` | **Met** | Re-running `seed_db.py` skips existing batches (`skipped_existing=true`) | None |
| Quarantine, don't drop (with exact reason) | `quarantine_records`, `raw_records` | **Met** | 17 invalid/conflicting rows preserved in `quarantine_records` with `failure_code` and `failure_reason` | None |

### Part B — Reconcile and size the money (20 Marks) — *Schema & Prerequisites Only in Phase 1.1*

| Assignment Requirement | Existing Module / Table | Status | Evidence | Remaining for Phase 2+ |
| :--- | :--- | :--- | :--- | :--- |
| Exception 1: SLA breach (Enterprise vs Standard) | `orders` (`customer_tier`, `promised_delivery_at`, `delivered_at`), `carrier_policies`, `exceptions` | **Prerequisites Met** | 8 Enterprise + 8 Standard breaches verified in `test_assignment_alignment.py` | Implement Phase 2 reconciliation rules |
| Exception 2: Billing overcharge (rate, cancelled, duplicate) | `invoices`, `orders`, `carrier_policies`, `financial_impacts` | **Prerequisites Met** | 8 overcharges, 3 cancelled-order bills, 2 logical duplicate invoices | Implement Phase 2 reconciliation rules |
| Exception 3: Stalled shipment (>48h without tracking update) | `orders`, `tracking_events.event_timestamp` | **Prerequisites Met** | 5 `DISPATCHED` orders verified >48h stale via `MAX(event_timestamp)` | Implement Phase 2 reconciliation rules |
| Exception 4: Orphan or conflict (incl. contradictory status) | `tracking_events`, `invoices`, `orders`, `quarantine_records` | **Fixed in 1.1** | 4 orphan tracking, 4 orphan invoices, `ORD-10090` (`CANCELLED` + `DELIVERED` event) | Implement Phase 2 conflict detector |
| Dollar impact in code (Decimal + NUMERIC) | `carrier_policies`, `orders`, `invoices`, `financial_impacts` | **Met** | All money uses `Decimal` + `NUMERIC(14,4)`; `$1,076.8080` verified | Implement Phase 2 impact persistence |
| Top 3 fixes ranked with numbers | — | **Deferred to Phase 2/3** | — | Implement in Phase 2/3 |

### Part C — Diagnose and write to the customer (15 Marks) — *Deferred to Phase 3*

- Plain-English root causes for top 3 exceptions citing exact order ID, timestamps, and invoiced vs contracted amounts.
- Two ready-to-send emails (carrier dispute notice + customer update) with programmatic DB grounding check.

### Part D — Customer handover pack & Live Dashboard (20 Marks + Deployment) — *Deferred to Phase 3/4*

- `CUSTOMER_HANDOVER.md` (1–2 pages for VP of Operations: diagnosis, Day 1 & next 30 days, runbook, 30-day KPIs).
- Live public dashboard with KPIs (`total $ at risk`, `SLA breach rate`, `overcharges found`, `quarantined records`), filters (`carrier`, `tier`, `exception type`), and side-by-side ERP/tracking/invoice inspection.

---

## 2. Outstanding Business Assumptions

1. **Illustrative Policies**: `carrier_policies` uses illustrative demo rates/penalties (`is_illustrative_demo=true`), as the assignment PDF does not specify SwiftShip's actual carrier contracts.
2. **Single Currency (`USD`)**: All seed records normalize to `USD`. Multi-currency FX conversion requires an explicit FX rate table in Phase 2 if non-USD invoices are introduced.
3. **Canonical Event Names**: Tracking `event_type` values use uppercase `PICKED_UP`, `IN_TRANSIT`, `DELAYED`, `OUT_FOR_DELIVERY`, `DELIVERED` corresponding to `PickedUp`, `InTransit`, `Delayed`, `OutForDelivery`, `Delivered` in the assignment.

---

## 3. Financial Exposure Validation Summary (Synthetic Dataset)

| Exposure Component | Records | Exact `Decimal` Calculation (USD) |
| :--- | :---: | :--- |
| Billing Overcharges | 8 (`ORD-10062..65`, `ORD-10092..95`) | `8 × $18.5000 = $148.0000` |
| SLA Penalties | 16 (8 Enterprise, 8 Standard) | `Policy penalties summed = $565.0000` |
| Cancelled Order Billing | 3 (`ORD-10087..89`) | `Billed amounts summed = $106.1277` |
| Logical Duplicate Invoices | 2 (`ORD-10096..97`) | `Duplicate invoice billed amounts = $89.6803` |
| Orphan Invoices | 4 (`CINV-ORPHAN-001..004`) | `4 × $42.0000 = $168.0000` |
| **Total Known Exposure** | **33** | **`$1,076.8080`** |
