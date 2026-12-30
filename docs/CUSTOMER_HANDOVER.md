# SWIFTSHIP — Customer Handover Pack

**Prepared For:** VP of Operations, SwiftShip Logistics  
**Prepared By:** Forward Deployed Engineering Team  
**Scope:** Connecting ERP Orders, Carrier Tracking, and Billing Ledgers

---

## 1. Executive Diagnosis — Where the Money Is Going

Our reconciliation of SwiftShip's three disconnected systems (100 valid ERP orders, 285 valid carrier tracking events, and 99 valid billing records across a **~9.8-day sample observation window** from `2026-12-01` to `2026-12-11`, using illustrative demo rate/SLA policies) identified **48 operational and billing exceptions** representing **`$1,196.8080 USD`** in total sample-window financial exposure.

> **Monthly Savings Opportunity Note:** Because this dataset spans ~9.8 days rather than a full 30-day calendar month, `$1,196.8080 USD` is **not** a verified monthly loss. Once 30 days of live SwiftShip data are ingested, monthly savings opportunity will be computed deterministically as:  
> `Projected 30-Day Opportunity = (Observed Period Exposure / Observed Window Days) × 30` (and separated between one-time AP recovery vs. recurring SLA penalty avoidance).

### Exposure by Exception Category
| Category | Exceptions | Financial Exposure (USD) | Nature of Value |
| :--- | :---: | :---: | :--- |
| **SLA Breaches** (16 delivered late, 5 overdue undelivered) | 21 | **$685.0000** | Future savings / SLA penalty avoidance |
| **Billing Overcharges** (8 rate overcharges, 3 cancelled-order bills, 2 duplicate invoices) | 13 | **$343.8080** | **Direct AP recovery / dispute** |
| **Orphan or Conflict** (4 orphan invoices, 4 orphan tracking, 1 contradictory status) | 9 | **$168.0000** | **Direct AP recovery / investigation** |
| **Stalled Shipments** (>48h without tracking update) | 5 | **$0.0000*** | Operational risk (*SLA impact counted above) |

### Exposure by Carrier
- **DHL:** 15 exceptions — **`$499.7198 USD`**
- **FedEx:** 15 exceptions — **`$349.5920 USD`**
- **UPS:** 18 exceptions — **`$347.4962 USD`**

### Top Three Corrective Actions (Ranked by Dollar Impact)
1. **Enterprise SLA Improvement & Carrier Escalation (`$490.0000 USD` — Future Savings):** 9 Enterprise shipments breached promised windows across DHL, FedEx, and UPS. Tightening carrier pickup cutoffs and escalating stalled Enterprise shipments (`ORD-10084`) protects high-tier accounts.
2. **Standard-Tier SLA Routing Optimization (`$195.0000 USD` — Future Savings):** 12 Standard shipments breached promised delivery windows. Adjusting promised-date buffers and carrier lane selection eliminates recurring penalty exposure.
3. **Orphan Invoice Investigation & Recovery (`$168.0000 USD` — Potential Recovery):** 4 carrier invoices (`$42.0000` each) billed SwiftShip with no matching ERP order. Holding payment until carriers supply valid shipment references prevents unverified spend.

*(In addition, `$148.0000` in rate overcharges, `$106.1277` in cancelled-order bills, and `$89.6803` in duplicate invoices represent immediate accounts-payable recovery.)*

---

## 2. Day 1 vs. Next 30 Days

### What Works Today (Day 1)
- **Safe Multi-Format Ingestion:** CSV and JSON uploads for ERP orders, carrier tracking webhooks, and billing ledgers with automatic date and currency normalization to USD.
- **Quarantine & Auditability:** 17 malformed or conflicting source records were safely quarantined with exact failure reasons instead of crashing or silently disappearing.
- **Automated Reconciliation:** Deterministic matching detects all 4 exception categories with zero double-counting and full order/tracking/invoice evidence.
- **Live Operations Dashboard:** Filterable exception queue, side-by-side record investigation, ingestion telemetry, and immutable audit trail.

### Next 30 Days (Weeks 2–4 Rollout)
- **Week 2 — IT & System Access:** Obtain read-only ERP export credentials, live carrier webhook/SFTP endpoints (DHL, FedEx, UPS), and AP ledger feed access.
- **Week 3 — Contract & SLA Calibration:** Replace illustrative demo rates in `carrier_policies` with SwiftShip's actual signed carrier rate cards, fuel surcharge tables, and Enterprise/Standard SLA penalty terms.
- **Week 4 — Production Ownership & Rollout:** Assign Finance Ops ownership for billing disputes (`DISPUTE_READY`) and Logistics Ops ownership for stalled/SLA escalations (`INVESTIGATING` / `ESCALATED`), then enable daily scheduled ingestion and reconciliation.

---

## 3. Operations Runbook

1. **Carrier Feed Goes Down:**
   - *Owner:* Logistics Ops / IT Support.
   - *Action:* Check `/ingestion` batch history for missed scheduled runs; verify carrier SFTP/webhook status; once restored, upload or replay the missed file (SHA-256 idempotency prevents duplicates). Escalate to carrier TAM if outage exceeds 4 hours.
2. **Quarantined Records Accumulate:**
   - *Owner:* Data Ops / Logistics Analyst.
   - *Action:* Open `/data-quality` and filter by `failure_code` (`MALFORMED_DATE`, `MISSING_IDENTIFIER`, `UNSUPPORTED_CURRENCY`, `CONFLICTING_RECORD`). Export affected rows, coordinate source correction with ERP/carrier team, and re-ingest corrected file. Escalate if quarantine rate exceeds 5% of a batch.
3. **ERP Batch Fails:**
   - *Owner:* IT / Platform Ops.
   - *Action:* Inspect `/ingestion` batch error summary (e.g., `MALFORMED_CSV`, `INVALID_ENCODING`). Fix export formatting or encoding (UTF-8) and resubmit the same batch; interrupted `PENDING`/`FAILED` batches resume safely without duplicating already-loaded orders.
4. **Duplicate Invoices Are Detected:**
   - *Owner:* Finance / AP Ops.
   - *Action:* Filter `/exceptions` by `BILLING_OVERCHARGE`, open the exception investigation drawer to compare primary vs. duplicate invoice IDs, transition status to `DISPUTE_READY`, and send the Carrier Dispute Notice.
5. **High-Priority SLA Exceptions Occur:**
   - *Owner:* Enterprise Account Ops.
   - *Action:* Filter `/exceptions` by `SLA_BREACH` + `ENTERPRISE` (or `STALLED_SHIPMENT`). Transition to `INVESTIGATING`, trigger carrier hub trace, and send the proactive Customer Update email before escalating to carrier account management if stalled > 48 hours.

---

## 4. 30-Day Success KPIs

*(Current production baselines require measurement once live SwiftShip feeds are connected in Week 2.)*

| KPI | Target Direction | Measurement Source |
| :--- | :--- | :--- |
| **Ingestion Success Rate** | ≥ 98% valid records per batch | `/ingestion` batch counts |
| **Quarantine Rate** | < 2% of total ingested rows | `/data-quality` open quarantine count |
| **Duplicate Invoice Catch Rate** | 100% blocked before AP payment | `DUPLICATE_INVOICE_LOGICAL` exceptions |
| **SLA Breach Rate (Enterprise)** | Tracked weekly by carrier | `SLA_BREACH_ENTERPRISE` / total Enterprise orders |
| **Billing Overcharge Rate** | Tracked weekly by carrier | `RATE_OVERCHARGE` + `CANCELLED_ORDER_BILLED` |
| **Dispute Recovery ($)** | Tracked monthly | `RESOLVED` billing exceptions |
| **Mean Time to Resolve (MTTR)** | < 48 hours for `CRITICAL`/`HIGH` | `resolved_at - detected_at` in `exceptions` |
