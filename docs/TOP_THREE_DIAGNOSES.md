# SWIFTSHIP — Top Three Individual Exception Diagnoses

**Source of Truth:** Persisted PostgreSQL `exceptions`, `financial_impacts`, `orders`, `invoices`, `tracking_events`, and `carrier_policies` (Reconciliation Run `c4ff3a5f-01d8-4de0-a2c3-8bb4acf9848b`, reference time `2026-12-10T00:00:00+00:00`).  
**Note:** These are the top 3 individual exception records ranked by financial impact (`exposure_amount` USD), distinct from the top 3 aggregate corrective action categories.

---

## 1. Exception #1 — Logical Duplicate Invoice (`DUP_INVOICE:DHL:CINV-00090`)

- **Exception ID:** `efb85f55-21b3-4986-9d4f-8e3d0028767c`
- **Order ID:** `ORD-10096` (Tracking: `TRK-200096`)
- **Customer Tier:** `ENTERPRISE` (`CUST-1016`)
- **Carrier:** `DHL`
- **Promised Delivery Timestamp:** `2026-12-02T20:00:00+00:00`
- **Actual Delivery Timestamp:** `2026-12-02T15:00:00+00:00` (`EVT-00268`, delivered on time)
- **Invoice IDs:** Primary `CINV-00089` (`INV-2026089`), Duplicate `CINV-00090` (`INV-2026090`)
- **Original Invoiced Amount & Currency:** `62.8377 USD` (`CINV-00090`)
- **Normalized USD Amount:** `$62.8377`
- **Contracted Amount:** `$62.8377` (already billed on `CINV-00089`; `$0.0000` allowed for a second invoice)
- **Exact Financial Impact:** **`$62.8377 USD`** (`DUPLICATE_BILLING_EXPOSURE`)
- **Root Cause:** DHL issued two distinct invoice IDs (`CINV-00089` and `CINV-00090`) for the same delivered Enterprise shipment (`ORD-10096`). Because the two invoices carried different source invoice IDs, simple webhook deduplication did not block the second bill.
- **Recommended Corrective Action:** Place `CINV-00090` (`INV-2026090`) on AP payment hold, issue a duplicate-billing dispute notice to DHL referencing primary invoice `CINV-00089`, and enforce order-level invoice uniqueness before payment release.

---

## 2. Exception #2 — Enterprise SLA Breach & Overdue In-Transit (`SLA_BREACH:ORD-10084`)

- **Exception ID:** `99a4394e-958c-4c62-87e7-d37207ea7d81`
- **Order ID:** `ORD-10084` (Tracking: `TRK-200084`)
- **Customer Tier:** `ENTERPRISE` (`CUST-1004`)
- **Carrier:** `DHL`
- **Promised Delivery Timestamp:** `2026-12-07T08:00:00+00:00`
- **Latest Tracking Timestamp:** `2026-12-06T02:00:00+00:00` (`EVT-00249`, `IN_TRANSIT`; `delivered_at` is `null`)
- **Invoice ID:** None (shipment not yet invoiced)
- **Original Invoiced Amount & Currency:** Not applicable (`$0.0000`)
- **Normalized USD Amount:** `$0.0000`
- **Contracted Expected Shipping Cost:** `$52.4177` (illustrative DHL Enterprise Priority policy; SLA threshold 36 hours)
- **Exact Financial Impact:** **`$60.0000 USD`** (`SLA_PENALTY_EXPOSURE`, illustrative Enterprise SLA penalty)
- **Root Cause:** Enterprise shipment `ORD-10084` was picked up (`2026-12-05T20:00:00+00:00`) and reached `IN_TRANSIT` (`2026-12-06T02:00:00+00:00`), then stalled with no tracking updates for `94.0` hours as of `2026-12-10T00:00:00+00:00`—exceeding its `2026-12-07T08:00:00+00:00` promised delivery window by `64.0` hours.
- **Recommended Corrective Action:** Escalate `TRK-200084` with DHL Enterprise Operations for immediate hub trace, proactively notify `CUST-1004` of the delay, and log the `$60.0000` SLA exposure for carrier performance review.

---

## 3. Exception #3 — Cancelled Order Billed (`CANCELLED_BILLED:ORD-10087:CINV-00082`)

- **Exception ID:** Connected to `ORD-10087` / `CINV-00082` (see `exceptions` table key `CANCELLED_BILLED:ORD-10087:CINV-00082`)
- **Order ID:** `ORD-10087` (Tracking: `TRK-200087`, ERP Status: `CANCELLED`)
- **Customer Tier:** `ENTERPRISE` (`CUST-1007`)
- **Carrier:** `DHL`
- **Promised Delivery Timestamp:** `2026-12-07T17:00:00+00:00`
- **Actual Delivery / Tracking Timestamp:** None (0 tracking events recorded; shipment never moved)
- **Invoice ID:** `CINV-00082` (`INV-2026082`)
- **Original Invoiced Amount & Currency:** `57.8821 USD`
- **Normalized USD Amount:** `$57.8821`
- **Contracted Amount:** `$0.0000` (cancelled shipment should not be billed)
- **Exact Financial Impact:** **`$57.8821 USD`** (`INVALID_BILLING_EXPOSURE`)
- **Root Cause:** ERP marked `ORD-10087` as `CANCELLED`, and DHL recorded zero pickup or transit tracking events, yet DHL billed `$57.8821 USD` on `CINV-00082` (`INV-2026082`). Because ERP cancellation status was not cross-checked against carrier billing, the invalid charge entered accounts payable.
- **Recommended Corrective Action:** Reject/dispute `CINV-00082` (`INV-2026082`) with DHL for full `$57.8821` credit memo recovery and block payment on any invoice linked to a `CANCELLED` ERP order with zero pickup scans.
