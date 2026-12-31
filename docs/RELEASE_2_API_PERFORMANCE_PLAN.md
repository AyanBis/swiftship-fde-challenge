# SWIFTSHIP — Release 2 API & Frontend Performance Plan

---

## R2-P1-02 — Lean Exception List Payloads + Server-Side Search & Exposure Sorting
- **Priority:** `P1`
- **Current behaviour:** `GET /api/v1/reconciliation/exceptions` (`backend/app/api/routes/reconciliation.py`) embeds the full `evidence_json` JSONB object on every list item (`53,189 B` for 48 rows, `14,297 B` / `26.9%` is `evidence_json`). `frontend/app/exceptions/page.tsx` fetches `limit: 200` (`~220 KB`) and performs text search and exposure sorting client-side.
- **Evidence:** Observed `53,189 B` payload for 48 rows (`18.77 ms` backend handler locally; `1.25 s` on Vercel).
- **Root cause:** `ExceptionListItem` shares full `evidence_json` even though `ExceptionsPage` fetches `GET /exceptions/{id}` (`ExceptionDetailResponse`) on row click, and the backend lacks `q` search and `sort_by=exposure_desc` parameters.
- **Proposed improvement:**
  1. Add `include_evidence: bool = False` query param on `GET /api/v1/reconciliation/exceptions` (omitting `evidence_json` by default on list views while keeping it on `GET /exceptions/{id}`).
  2. Add server-side `q` (`ILIKE` on `exception_key`, `summary`, `exception_code`) and `sort_by` (`detected_at`, `exposure_desc`, `exposure_asc`) with SQL `LEFT JOIN` to `financial_impacts`.
  3. Reduce frontend default page size from `limit: 200` to `limit: 50` with proper pagination controls.
- **Expected benefit:** `~30–40%` smaller list payloads per row and `4x` fewer rows fetched on `/exceptions` (`~13 KB` vs `~220 KB`), plus accurate sorting across >200 exceptions.
- **Risks:** Any API consumer reading `evidence_json` from the list endpoint must pass `include_evidence=true`. Mitigated by keeping `evidence_json: {}` default or optional field in `ExceptionListItem`.
- **Dependencies:** Minor frontend `reconciliationApi.listExceptions` parameter update.
- **Acceptance criteria:** `GET /exceptions?limit=50` payload `< 38 KB`; `/exceptions` search and exposure sort execute server-side across all pages.
- **Measurement method:** HTTP payload byte measurement + Playwright E2E filter/sort verification.

---

## R2-P2-01 — Dynamic-Import `Recharts` on `/dashboard`
- **Priority:** `P2`
- **Current behaviour:** `frontend/app/dashboard/page.tsx` statically imports `ExposureCharts` (`recharts`), inflating `/dashboard` First Load JS to `228 kB` (vs `114–124 kB` for all other routes).
- **Evidence:** `next build` output shows `/dashboard` page chunk is `112 kB` (`228 kB` First Load JS), more than double `/exceptions` (`124 kB`).
- **Root cause:** Eager bundle inclusion of `recharts` in the `/dashboard` entry chunk.
- **Proposed improvement:** Wrap `ExposureCharts` with `next/dynamic(..., { ssr: false, loading: <Skeleton /> })` so KPI cards and exception tables hydrate immediately while Recharts loads asynchronously.
- **Expected benefit:** Reduces `/dashboard` initial blocking JS by `~80–100 kB`, improving FCP/LCP on mobile and slow connections without changing visual design.
- **Risks:** Brief chart skeleton flash on initial load. Mitigated with fixed-height skeleton container (zero layout shift / CLS).
- **Dependencies:** None.
- **Acceptance criteria:** `next build` `/dashboard` First Load JS drops significantly; Playwright E2E charts render with zero console errors.
- **Measurement method:** `next build` route size report + Lighthouse / Playwright timing.
