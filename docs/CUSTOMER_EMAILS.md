# SWIFTSHIP — Ready-to-Send Customer & Carrier Emails

**Grounding Status:** Every order ID, invoice ID, tracking number, timestamp, and dollar figure below is sourced directly from the SWIFTSHIP PostgreSQL database and validated by `scripts/validate_email_grounding.py`.

---

## Email 1: Carrier Dispute Notice (DHL Duplicate Billing — `CINV-00090`)

**To:** `[CARRIER_BILLING_DISPUTES_EMAIL — DHL Accounts Receivable]`  
**From:** `[SWIFTSHIP_AP_OPERATIONS_EMAIL]`  
**Subject:** Billing Dispute Notice — Duplicate Invoice `CINV-00090` (`INV-2026090`) for Order `ORD-10096` (`$62.8377` USD)

Dear `[DHL_BILLING_CONTACT_NAME]`,

We are writing to formally dispute duplicate invoice `CINV-00090` (`INV-2026090`) in the amount of `$62.8377` USD, billed for shipment `ORD-10096` (tracking number `TRK-200096`).

**Dispute Summary & Supporting Evidence:**
- **Order ID:** `ORD-10096` (Tracking: `TRK-200096`, Service: Enterprise Priority)
- **Delivery Timestamp:** `2026-12-02T15:00:00+00:00` (delivered prior to promised window `2026-12-02T20:00:00+00:00`)
- **Contracted Amount:** `$62.8377` USD
- **Primary Invoice Already Billed:** `CINV-00089` (`INV-2026089`) for `$62.8377` USD
- **Disputed Duplicate Invoice:** `CINV-00090` (`INV-2026090`) for `$62.8377` USD
- **Total Disputed / Recoverable Amount:** `$62.8377` USD

Our reconciliation records confirm that `ORD-10096` represents a single physical shipment and was already billed in full under `CINV-00089`. Invoice `CINV-00090` is a duplicate charge for the same shipment.

**Requested Action & Deadline:**
Please void invoice `CINV-00090` (`INV-2026090`) or issue a full credit memo for `$62.8377` USD, and confirm receipt of this dispute by `[RESPONSE_DEADLINE_DATE — e.g., 5 business days from send date]`.

Sincerely,  
`[SWIFTSHIP_FINANCE_OPS_OWNER]`  
SwiftShip Logistics Operations

---

## Email 2: Customer Update (`ORD-10084` — Stalled & Overdue Enterprise Shipment)

**To:** `[CUSTOMER_PRIMARY_CONTACT_EMAIL — Account CUST-1004]`  
**From:** `[SWIFTSHIP_CUSTOMER_SUCCESS_EMAIL]`  
**Subject:** Proactive Shipment Update — Order `ORD-10084` (`TRK-200084`)

Dear `[CUSTOMER_CONTACT_NAME]`,

We are writing to provide a proactive status update regarding your Enterprise shipment `ORD-10084` (carrier: `DHL`, tracking number: `TRK-200084`).

**What Happened & Current Status:**
- **Order Reference:** `ORD-10084` (Customer Account: `CUST-1004`)
- **Current Shipment Status:** `DISPATCHED` (`IN_TRANSIT` — delayed)
- **Promised Delivery Window:** `2026-12-07T08:00:00+00:00`
- **Last Carrier Scan:** `IN_TRANSIT` recorded at `2026-12-06T02:00:00+00:00` (Event `EVT-00249`)

Because no new carrier scan has been received since `2026-12-06T02:00:00+00:00`, the shipment has missed its `2026-12-07T08:00:00+00:00` promised delivery window.

**Action Being Taken:**
Our operations team has flagged `ORD-10084` as a high-priority stalled Enterprise shipment and has initiated an urgent carrier trace with `DHL` to locate `TRK-200084` and expedite final delivery. This shipment is also logged under our Enterprise SLA tracking (`$60.0000` USD SLA penalty exposure under review).

**Next Update Commitment:**
We will provide you with a confirmed carrier trace update and revised delivery ETA within `[NEXT_UPDATE_WINDOW — e.g., 4 business hours]`.

Sincerely,  
`[SWIFTSHIP_OPERATIONS_LEAD]`  
SwiftShip Logistics Operations
