# SWIFTSHIP — Part D Acceptance Report (Customer Handover & Live Dashboard)

**Status:** PASS (Publicly Deployed & Verified at `https://swiftship-fde-challenge.vercel.app`)

- **Customer Handover Pack** ([CUSTOMER_HANDOVER.md](../CUSTOMER_HANDOVER.md), [CUSTOMER_HANDOVER.md](CUSTOMER_HANDOVER.md)):
  - 1–2 page plain-English executive pack for SwiftShip's VP of Operations.
  - Explicitly distinguishes the `9.75`-day sample window (`$1,196.8080 USD`) from a 30-day monthly loss and never extrapolates one-time AP recovery into monthly savings.
  - Covers Day 1 capabilities, Next 30 Days IT/ERP/carrier rollout, 5-scenario Operations Runbook, and 30-day KPIs.
- **Live Dashboard** (`frontend/app/dashboard/page.tsx` + 8 operational routes):
  - Displays Total Dollars at Risk, SLA Breach Rate, Overcharges Found, Quarantined Records, Potential AP Recovery vs. SLA Exposure, Control Tower feed health, Recharts breakdowns, Top 3 Corrective Actions, and inline filterable Exception Explorer + Side-by-Side Evidence Drawer.
  - Public read-only access requires no API key; mutating endpoints are protected by `ADMIN_API_KEY` in production.
