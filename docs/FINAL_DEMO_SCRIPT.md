# SWIFTSHIP — 2–3 Minute Customer Walkthrough Video Script & Storyboard

**Target URL:** https://swiftship-fde-challenge.vercel.app  
**Duration:** 2 minutes 30 seconds  
**Recording Status:** Ready-to-record storyboard (no MP4 file has been pre-recorded in this headless workspace).

---

## Recording Storyboard

| Scene | Time | Screen | Visual Action & Narration |
|---|---|---|---|
| **1. Problem & Overview** | `0:00–0:30` | `/dashboard` | Show `Public Viewer`, `API: Online`, `DB: Connected`. Explain SwiftShip's 3 disconnected systems and the `48` exceptions / `$1,196.8080` Cumulative Identified Exposure (`$511.8080` AP recovery vs `$685.0000` illustrative SLA penalty). |
| **2. Exception Triage** | `0:30–1:00` | `/exceptions` | Filter by `UPS` (`18 of 18`) and `BILLING_OVERCHARGE`; highlight server-side pagination and click an exception row. |
| **3. Investigation & Grounded Diagnosis** | `1:00–1:40` | `/investigations` | Show the **Chronological Event Timeline**, side-by-side ERP / Tracking / Invoice cards, and click **Generate Grounded Diagnosis** (highlighting `Grounding Verified` + deterministic fallback). |
| **4. Operator Actions & Audit** | `1:40–2:05` | `/investigations` & `/audit` | Show **Approve Dispute**, **Escalate**, and **Mark Resolved** with confirmation/reason prompt and immutable **Case Action & Audit History**. |
| **5. Dirty Feed & Quarantine Replay** | `2:05–2:30` | `/ingestion` & `/data-quality` | Show **Dirty-Feed Simulation Studio** (including renamed-column ERP drift) and **Edit & Replay Quarantined Record** preserving `Original Raw Payload`. |
