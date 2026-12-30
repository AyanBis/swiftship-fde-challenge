# SWIFTSHIP — Part C Acceptance Report (Diagnoses & Customer Emails)

**Status:** PASS (Programmatically Grounded Against PostgreSQL)

- **Top 3 Individual Exception Diagnoses** ([TOP_THREE_DIAGNOSES.md](TOP_THREE_DIAGNOSES.md)):
  1. `DUP_INVOICE:DHL:CINV-00090` (`ORD-10096`, `DHL`, `ENTERPRISE`, `$62.8377 USD`)
  2. `SLA_BREACH:ORD-10084` (`ORD-10084`, `DHL`, `ENTERPRISE`, `$60.0000 USD` illustrative SLA penalty, no invoice)
  3. `CANCELLED_BILLED:ORD-10087:CINV-00082` (`ORD-10087`, `DHL`, `ENTERPRISE`, `$57.8821 USD`)
- **Two Ready-to-Send Emails** ([CUSTOMER_EMAILS.md](CUSTOMER_EMAILS.md)):
  - Carrier Dispute Notice (`CINV-00090` / `INV-2026090` for `ORD-10096`, `$62.8377 USD`).
  - Customer Update (`ORD-10084` / `TRK-200084` for `CUST-1004`).
- **Grounding Check**: `scripts/validate_email_grounding.py` verified every order ID, invoice ID, tracking number, event ID, timestamp, and dollar figure against PostgreSQL (`GROUNDING PASSED`).
