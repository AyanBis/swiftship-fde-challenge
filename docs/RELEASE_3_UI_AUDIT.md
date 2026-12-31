# SWIFTSHIP — Release 3 Frontend & UX Audit

**Audit Date:** 2026-12-31  
**Baseline Branch:** `main` (`dfb538e`) → Working Branch: `feat/release-3-enterprise-experience`  
**Stack:** Next.js `15.5.31`, React `19`, TypeScript, Tailwind CSS `4`, Recharts, Lucide Icons

---

## 1. Executive Summary
SWIFTSHIP's functional architecture, backend integration, and Public Viewer security separation are solid. However, the frontend currently reads like an engineering prototype assembled screen-by-screen rather than a unified enterprise operations platform:
- Design tokens exist in `globals.css` (`--bg-surface`, `--border-subtle`), but components hardcode raw hex colors and duplicate `<select>`, `<input>`, `<table>`, and KPI card markup across all 8 routes.
- `/investigations` and `ExceptionDetailPanel` lack a unified chronological timeline, expected-vs-actual variance callout, and searchable case switcher.
- `/financials` omits the distinction between Historical Disputed Billing (`$511.8080`) and Illustrative SLA Penalty Exposure (`$685.0000`) on its own dedicated page.
- `/audit` fetches `reconciliation_runs` and `ingestion_batches` into state but never renders them, and prints raw `JSON.stringify(log.new_state)` in a truncated cell.
- Several tables and interactive rows lack keyboard activation, active-row highlights, and explicit `aria-label`s.

---

## 2. Screen-by-Screen Findings & Prioritized Plan

| Priority | Area | Finding | Planned Remediation |
|---|---|---|---|
| **P0** | **Design System (`Phase 1`)** | No shared `Select`, `Input`, `KpiCard`, `StatusBadge`, or `Toast` primitives; no `prefers-reduced-motion` or skip-to-content link | Expand `globals.css` tokens + `prefers-reduced-motion`; add `KpiCard`, `FormField`/`Input`/`Select`, `StatusBadge`, `Toast` feedback, and accessible `AppShell` skip link |
| **P0** | **Investigation Workspace (`Phase 4`)** | Flat cards without chronological timeline, discrepancy variance summary, or searchable case list | Build chronological event timeline (promised vs actual, late/out-of-order flags), Expected-vs-Actual financial variance banner, and searchable case selector |
| **P1** | **Dashboard Control Tower (`Phase 2`)** | Financial risk, operational risk, data quality, and connectivity have flat visual hierarchy; Recharts tooltip lacks count + USD formatting | Group KPIs + exposure distinction (Identified vs Outstanding Unresolved vs Resolved) cleanly; upgrade `ExposureCharts` tooltips/labels; refine corrective action cards |
| **P1** | **Exceptions Case Management (`Phase 3`)** | No active-filter count / "Clear filters" action, no active row highlight or keyboard row selection, detail panel buried below pagination | Add active filter summary + reset, severity/status badges, keyboard-accessible row selection with active state, and prominent investigation drawer/panel |
| **P1** | **Ingestion Experience (`Phase 5`)** | Plain file input without drag-and-drop zone, format/4 MB limit guidance, or batch lineage loading/error feedback | Add structured dropzone with format/size guidance, clear batch status pills, and inline lineage inspection state |
| **P1** | **Data Quality (`Phase 6`)** | Failure codes lack plain-English descriptions; quarantined payload inspector lacks close/active-row state | Add failure-code legend/descriptions, clear drift signal cards, and dismissible payload inspector |
| **P1** | **Financials & Audit (`Phase 7`)** | `/financials` omits AP recovery vs SLA penalty distinction & carrier table; `/audit` ignores fetched `runs`/`batches` and dumps raw JSON | Add AP Recovery vs SLA Exposure cards + Carrier breakdown to `/financials`; render Reconciliation Runs, Ingestion Batches, and structured `System` vs `Operator` audit timeline in `/audit` |
| **P2** | **Settings & Shared UX (`Phase 8–9`)** | `/settings` uses `EmptyState` for server config; `Topbar` wraps tightly on `390px` mobile | Replace `EmptyState` with structured read-only Configuration & Security Posture summary; tighten mobile `Topbar` spacing |

---

## 3. Non-Negotiable Constraints Preserved
- Zero changes to backend API contracts, financial `Decimal` calculations, database schemas, migrations, or production data/environment variables.
- All displayed figures remain 100% derived from live backend API responses.
