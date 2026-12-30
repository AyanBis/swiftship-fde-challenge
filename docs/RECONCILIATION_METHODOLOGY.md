# SWIFTSHIP — Reconciliation Methodology

**Phase:** 3 (Deterministic Reconciliation & Exception Intelligence Engine)  
**Authoritative Source:** `docs/assignment.pdf` (Part B)

---

## 1. Matching & Operational Chronology (`matching.py`)

- **Order-to-Tracking**: Matched via `tracking_events.order_id` or `orders.tracking_number`. Events per order are sorted by `(event_timestamp ASC, received_at ASC, id ASC)` so operational chronology is determined by `event_timestamp` rather than webhook arrival order.
- **Order-to-Invoice**: Matched via `invoices.order_id`, `orders.tracking_number`, or `orders.source_order_id`, sorted deterministically by `(invoice_date ASC, source_invoice_id ASC)`.

---

## 2. Four Exception Categories (`evaluators.py`)

1. **SLA Breach (`SLA_BREACH`)**:
   - Triggered when `delivered_at > promised_delivery_at` (delivered late) or `order_status != 'CANCELLED'` and undelivered with `reference_time > promised_delivery_at` (overdue undelivered).
   - Distinguishes `SLA_BREACH_ENTERPRISE` (`HIGH`) and `SLA_BREACH_STANDARD` (`MEDIUM`).
   - Financial impact: `sla_penalty_amount` from `carrier_policies` (explicitly marked `is_illustrative_demo=true`).

2. **Billing Overcharge (`BILLING_OVERCHARGE`)**:
   - **Cancelled Order Billed (`CANCELLED_ORDER_BILLED`)**: Any invoice for an order with `order_status == 'CANCELLED'` (`INVALID_BILLING_EXPOSURE` = full normalized `billed_amount` USD).
   - **Rate Overcharge (`RATE_OVERCHARGE`)**: Primary invoice exceeds contracted USD rate (`(base_rate + rate_per_kg * weight_kg) * (1 + fuel_surcharge_pct)`) by more than `max(invoice_tolerance_abs, contracted * invoice_tolerance_pct)` (`OVERCHARGE_EXPOSURE` = `billed_amount - contracted`).
   - **Logical Duplicate Invoice (`DUPLICATE_INVOICE_LOGICAL`)**: Distinct `source_invoice_id` billing an already-billed active order (`DUPLICATE_BILLING_EXPOSURE` = full normalized `billed_amount` USD).

3. **Stalled Shipment (`STALLED_SHIPMENT`)**:
   - Triggered when `order_status` is not `DELIVERED` or `CANCELLED`, latest chronological event is not `DELIVERED` (including `IN_TRANSIT`, `DELAYED`, `OUT_FOR_DELIVERY`), and `reference_time - latest_event.event_timestamp > 48 hours`.

4. **Orphan or Conflict (`ORPHAN_OR_CONFLICT`)**:
   - `ORPHAN_TRACKING_EVENT`: `tracking_events` with no matching ERP order.
   - `ORPHAN_INVOICE`: `invoices` with no matching ERP order (`INVALID_BILLING_EXPOSURE` = full `billed_amount` USD).
   - `CONTRADICTORY_STATUS`: `CANCELLED` order with tracking events, or `CREATED` order with a `DELIVERED` event.

---

## 3. Double-Counting Protection

- Every exception has a deterministic `exception_key` and every financial impact has a deterministic `impact_key` enforced as `UNIQUE` in PostgreSQL.
- Cancelled-order invoices are attributed solely to `CANCELLED_ORDER_BILLED` (never also evaluated as rate overcharges or duplicate invoices).
- On active orders, only the primary invoice is evaluated for `RATE_OVERCHARGE`; subsequent distinct invoices are attributed solely to `DUPLICATE_INVOICE_LOGICAL`.

---

## 4. Top-3 Corrective Action Prioritization (`intelligence.py`)

Ranks exception categories by actual persisted `Decimal` exposure and explicitly distinguishes:
- **`POTENTIAL_RECOVERY`**: Disputable historical charges (`RATE_OVERCHARGE`, `CANCELLED_ORDER_BILLED`, `DUPLICATE_INVOICE_LOGICAL`, `ORPHAN_INVOICE`).
- **`FUTURE_SAVINGS`**: Operational SLA improvements (`SLA_BREACH_ENTERPRISE`, `SLA_BREACH_STANDARD`).

---

## 5. Known Limitations

- Policies in `carrier_policies` are illustrative demo terms (`is_illustrative_demo=true`), not actual SwiftShip carrier contracts.
- Automated detection does not recover funds automatically; carrier disputes require operator execution.
