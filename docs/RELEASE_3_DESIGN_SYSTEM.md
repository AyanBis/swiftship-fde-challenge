# SWIFTSHIP — Release 3 Design System

## 1. Visual Foundation
- **Canvas & Surfaces:** `#090d16` (`--bg-canvas`), `#0f1623` (`--bg-surface`), `#151e2e` (`--bg-elevated`), `#1b2538` (`--bg-hover`).
- **Borders:** `#1f2b3e` (`--border-subtle`), `#2c3b54` (`--border-strong`).
- **Typography & Numbers:** Sans-serif UI text with `.tabular-nums` (`font-variant-numeric: tabular-nums`) on all monetary amounts and counts, and monospace for source IDs, exception keys, and UTC timestamps.
- **Semantic Accents:** Cyan (`#22d3ee`) primary/investigating, Emerald (`#10b981`) resolved/connected/recovery, Amber (`#f59e0b`) warning/open/quarantine, Rose (`#f43f5e`) critical/high/failed.

## 2. Shared UI Primitives (`frontend/components/ui/`)
- **`Card`, `CardHeader`, `CardTitle`, `CardContent` (`card.tsx`):** Unified `rounded-lg border border-[#1f2b3e] bg-[#0f1623]` container.
- **`Button` (`button.tsx`):** `primary`, `secondary`, `ghost` variants with `focus-visible:ring-2 focus-visible:ring-cyan-400/60`.
- **`Badge` & `StatusBadge` (`badge.tsx`, `status-badge.tsx`):** Consistent semantic mapping across all exception categories, severities, lifecycle statuses, and ingestion/quarantine states.
- **`Input` & `Select` (`input.tsx`, `select.tsx`):** Standardized `h-9` form controls with hover border `#3b4f6e` and cyan focus ring.
- **`KpiCard` (`kpi-card.tsx`):** Executive metric card primitive with tone-aware value styling (`cyan`, `emerald`, `amber`, `rose`, `neutral`).

## 3. Accessibility & Motion
- **Skip Link:** `AppShell` provides a keyboard-accessible `Skip to main content` link targeting `#main-content`.
- **Keyboard Tables:** Interactive rows in `/dashboard`, `/exceptions`, and `/data-quality` support `tabIndex={0}` and `Enter`/`Space` activation.
- **Reduced Motion:** `globals.css` honors `@media (prefers-reduced-motion: reduce)`.
