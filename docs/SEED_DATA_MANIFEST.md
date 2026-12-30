# SWIFTSHIP — Seed Data Manifest

**Dataset Name:** `swiftship_phase1_synthetic`  
**Random Seed:** `20261230`  
**Disclaimer:** This dataset is **100% synthetic** and does not represent real SwiftShip operational data or actual carrier contracts.

---

## 1. Source Record Counts

Generated in `data/seed/` by `scripts/generate_seed_data.py`:

| Source File | Total Source Rows | Valid Canonical Rows | Duplicate Rows | Quarantined Rows |
| :--- | :---: | :---: | :---: | :---: |
| `erp_orders.json` | 105 | 100 | 0 | 5 |
| `carrier_tracking.json` | 293 | 285 | 4 | 4 |
| `carrier_billing.json` | 109 | 99 | 2 | 8 |
| **Total** | **507** | **484** | **6** | **17** |

---

## 2. Illustrative Demo Policies (`carrier_policies`)

6 illustrative demo policies (`is_illustrative_demo=true`, currency `USD`) covering `FEDEX`, `UPS`, and `DHL` across `ENTERPRISE` and `STANDARD` customer tiers.

---

## 3. Dirty-Record & Scenario Distribution

| Scenario | Count | Expected Phase 1 Ingestion / Phase 2 Reconciliation Outcome |
| :--- | :---: | :--- |
| Normal successful shipments (`ORD-10001`..`ORD-10061`) | 61 | Valid `orders`, `tracking_events`, and matched `invoices` (includes mixed valid date/currency formats on `ORD-10010..13`, `CINV-00010..12`) |
| Invoice overcharges (`ORD-10062`..`ORD-10065`, `ORD-10092`..`ORD-10095`) | 8 | Valid rows; `$18.5000` accessorial overcharge each (`$148.0000` total exposure) |
| Enterprise SLA breaches (`ORD-10066`..`ORD-10073`) | 8 | Delivered after `promised_delivery_at`; `$50.0000`–`$60.0000` SLA penalty per policy |
| Standard-tier SLA breaches (`ORD-10074`..`ORD-10081`) | 8 | Delivered after `promised_delivery_at`; `$15.0000`–`$20.0000` SLA penalty per policy |
| Stalled shipments (`ORD-10082`..`ORD-10086`) | 5 | `DISPATCHED` with no `DELIVERED` event (>48h without tracking update) |
| Cancelled orders (`ORD-10087`..`ORD-10091`, 3 billed) | 5 | 3 improperly billed (`CANCELLED_ORDER_BILLED`, `$106.1277` exposure) |
| Contradictory status (`ORD-10090`) | 1 | `orders.order_status = 'CANCELLED'` with `DELIVERED` tracking event |
| Duplicate tracking webhooks | 4 | `raw_records.ingestion_status = 'DUPLICATE'`; no duplicate `tracking_events` |
| Late-arriving tracking event (`ORD-10098`) | 1 | `is_late_arrival = true` (`received_at` +72h after `event_timestamp`) |
| Out-of-order tracking event (`ORD-10099`) | 1 | `is_out_of_order = true` (`DELIVERED` timestamp earlier than `IN_TRANSIT`) |
| Duplicate billing webhooks (exact `source_invoice_id`) | 2 | `raw_records.ingestion_status = 'DUPLICATE'`; no duplicate `invoices` |
| Logical duplicate invoices (`ORD-10096`, `ORD-10097`) | 2 | Distinct `source_invoice_id` billing same `order_id` twice (`$89.6803` exposure) |
| Orphan tracking events (`TRK-ORPHAN-001`..`004`) | 4 | Valid `tracking_events` with `order_id = NULL` |
| Orphan invoices (`CINV-ORPHAN-001`..`004`) | 4 | Valid `invoices` with `order_id = NULL` (`$42.0000` each = `$168.0000` exposure) |
| Malformed dates (ERP: 1, Tracking: 2, Billing: 2) | 5 | Quarantined in `quarantine_records` (`MALFORMED_DATE`) |
| Missing identifiers (ERP: 2 incl. missing `carrier_code`, Tracking: 2, Billing: 2) | 6 | Quarantined in `quarantine_records` (`MISSING_IDENTIFIER`) |
| Invalid amounts (ERP: 1, Billing: 2) | 3 | Quarantined in `quarantine_records` (`INVALID_AMOUNT`) |
| Conflicting source records (ERP: 1, Billing: 2) | 3 | Quarantined in `quarantine_records` (`CONFLICTING_RECORD`) |

---

## 4. Known Deterministic Financial Exposures (USD)

- **Overcharge Exposure**: `148.0000`
- **SLA Penalty Exposure**: `565.0000`
- **Cancelled Order Billing Exposure**: `106.1277`
- **Logical Duplicate Invoice Exposure**: `89.6803`
- **Orphan Invoice Exposure**: `168.0000`
- **Total Known Exposure**: `1076.8080`

---

## 5. Known Limitations

- Carrier policies (`carrier_policies`) are illustrative demo values (`is_illustrative_demo=true`).
- Single currency (`USD`) is used; multi-currency conversion requires an explicit FX rate table in Phase 2.
