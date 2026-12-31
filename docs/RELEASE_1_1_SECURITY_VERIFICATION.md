# SWIFTSHIP — Release 1.1 Security Verification

**Branch:** `fix/release-1-audit-remediation`  
**Date:** 2026-12-31

---

## 1. Rate-Limiter & Proxy Security Verification

- **Sliding-Window Boundary Burst (`P2-01`):** `test_sliding_window_prevents_boundary_burst_and_sets_retry_after` sends `10` requests at `t=59s` (window 0) and attempts an `11th` at `t=61s` (window 1). Blocked with `429 RATE_LIMIT_EXCEEDED` and `Retry-After` header.
- **Trusted Proxy & IP Validation (`P2-02`):** `test_proxy_header_handling_ipv4_ipv6_and_malformed` verifies:
  - `is_vercel=False, trust_proxy=False` ignores all forwarded headers.
  - `is_vercel=True` honors `X-Vercel-Forwarded-For` (IPv4 & IPv6 validated via `ipaddress.ip_address`).
  - `trust_proxy=True` parses `X-Forwarded-For` from the **right** (closest hop), blocking left-most spoofed entries.
  - Malformed IPs (`<script>`, `not-an-ip`) are rejected safely.
- **Failure Policy (`P2-03`):** `test_production_fails_closed_on_db_outage_timeout_and_missing_table_then_recovers` verifies:
  - Production `OperationalError` / `ProgrammingError` returns **`503 RATE_LIMIT_UNAVAILABLE`** on mutations while public read `GET /api/health` remains `200 OK`.
  - Subsequent DB recovery restores `200 OK`.
- **Bounded Cleanup (`P2-04`):** `test_bounded_bucket_cleanup_preserves_active_buckets` verifies `prune_expired_buckets()` deletes expired rows (`LIMIT 100`) using `idx_rate_limit_buckets_window_start` without touching active buckets.
- **Operator Attribution (`P2-05`):** `GET /api/v1/auth/status` returns `actor: "operator:<8-char-sha256>"` when authenticated and `actor: null` in `public_viewer` mode, never exposing `ADMIN_API_KEY`.

---

## 2. Dependency Security Verification

- **Backend (`pip-audit -r backend/requirements.txt` + `pip check`):** `0` known vulnerabilities, `0` broken requirements.
- **Frontend (`npm audit --omit=dev`):** `2` remaining (`0` critical; `1` high `postcss <=8.5.22` build-time CSS only, `1` moderate `next` requiring `16.5.3` major upgrade).
- **Frontend (`npm audit`, all dev+prod):** `4` remaining (`0` critical — `vitest@4.1.12` eliminated all `3` dev-only criticals).
