# SWIFTSHIP — Part B Acceptance Report (Reconciliation & Financial Intelligence)

**Status:** PASS (Verified Locally & on Live Supabase Run `4f32996e-4392-4fc2-a005-fdc7a1a0fb4b`)

- **Four Exception Categories**:
  - `SLA_BREACH`: `21` exceptions (`$685.0000` USD — illustrative Enterprise & Standard SLA penalties).
  - `BILLING_OVERCHARGE`: `13` exceptions (`$343.8080` USD — 8 rate overcharges `$148.0000`, 3 cancelled-order bills `$106.1277`, 2 logical duplicate invoices `$89.6803`).
  - `ORPHAN_OR_CONFLICT`: `9` exceptions (`$168.0000` USD — 4 orphan invoices, 4 orphan tracking events, 1 contradictory status `ORD-10090`).
  - `STALLED_SHIPMENT`: `5` exceptions (`$0.0000` USD — >48h without tracking update; exact 48h boundary verified excluded).
- **Exact Financial Reconciliation**:
  - Total persisted `financial_impacts` ledger sum = **`$1,196.8080 USD`** (`DHL`: `$499.7198`, `FEDEX`: `$349.5920`, `UPS`: `$347.4962`).
  - Zero duplicate `impact_key` rows; zero double-counting across overlapping categories.
- **Observation Window & Distinction**:
  - Sample spans `9.75` days (`2026-12-01T08:00:00Z` to `2026-12-11T02:00:00Z` across ERP, tracking, and billing), separated into Historical Disputed Billing / Potential One-Time AP Recovery (`$511.8080`), Illustrative SLA Penalty Exposure (`$685.0000`), and Non-Financial Operational Risks (`10` records). One-time recoveries are never multiplied by `30 / 9.75`.
- **Top 3 Corrective Actions**: `SLA_BREACH_ENTERPRISE` (`$490.0000`), `SLA_BREACH_STANDARD` (`$195.0000`), `ORPHAN_INVOICE` (`$168.0000`).
