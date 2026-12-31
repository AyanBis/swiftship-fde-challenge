# SWIFTSHIP — Serverless-Aware Rate Limiting Design

**Date:** 2026-12-31  
**Module:** `backend/app/core/security.py`, `backend/app/models/security.py`, `backend/alembic/versions/a1b2c3d4e5f6_release1_rate_limit_buckets.py`

---

## 1. Architecture Decision

On Vercel Functions, an in-memory dictionary (`_RATE_BUCKETS`) is scoped to a single warm Python container and cannot coordinate limits across concurrent instances or cold starts. Rather than introducing Redis or another external service, SWIFTSHIP uses **PostgreSQL-backed sliding-window counters (`rate_limit_buckets`)** for administrative mutations, paired with **Vercel WAF / platform protection** at the edge.

### Why PostgreSQL Sliding-Window + Trusted Proxy Resolution
- **Zero new infrastructure:** Reuses the existing Supabase PostgreSQL connection (`NullPool` + PgBouncer transaction pooler).
- **Eliminates fixed-window boundary bursts (`P2-01`):** Weights the previous window (`prev_count * (60 - elapsed)/60`) plus current window (`request_count`) inside an atomic `SELECT ... FOR UPDATE` transaction, rejecting bursts across window boundaries with `429 RATE_LIMIT_EXCEEDED` and an accurate `Retry-After` header.
- **Bounded retention (`P2-04`):** `idx_rate_limit_buckets_window_start` + opportunistic bounded `DELETE ... LIMIT 100` cleanup (`prune_expired_buckets`) prevents unbounded table growth without table locks or background daemons.

---

## 2. Trusted Proxy Origin & Privacy Controls (`P2-02`)

1. **Trusted Proxy Guard (`resolve_client_ip`):**
   - Only when `settings.is_vercel` is true does the backend inspect `X-Vercel-Forwarded-For` -> `X-Real-IP`.
   - When `TRUST_PROXY_HEADERS=true` outside Vercel, `X-Forwarded-For` is parsed from the **right** (closest trusted hop) rather than `parts[0]` (which is attacker-spoofable).
   - All candidate IPs are validated via Python `ipaddress.ip_address()` (supporting IPv4 and IPv6 and rejecting malformed strings).
   - Outside trusted proxies, all forwarded headers are ignored and `request.client.host` is used directly.
2. **Privacy-Preserving Bucket Keys (`hash_bucket_key`):**
   - Keys are `SHA-256(f"{route_group}:{client_ip}")`. Raw IP addresses, `X-API-Key` values, and request payloads are never persisted in `rate_limit_buckets`.

---

## 3. Failure Policy (`P2-03`)

- **Public read endpoints:** Fail-open (not throttled by the mutation rate limiter).
- **Sensitive mutation endpoints in `production`:** **Fail-closed** (`503 RATE_LIMIT_UNAVAILABLE`) if PostgreSQL is unreachable, times out, or `rate_limit_buckets` is missing—preventing distributed rate-limit bypasses across serverless instances.
- **Local `development`:** Falls back to `_RATE_BUCKETS` in-memory sliding window with a warning log.

---

## 4. Verification (`backend/tests/test_rate_limiting.py`)

- `test_proxy_header_handling`: Verifies forwarded headers are ignored when untrusted and `X-Vercel-Forwarded-For` / `X-Forwarded-For` are honored when trusted.
- `test_rate_limit_threshold_and_window_reset`: Verifies `10` allowed `/reconciliation/run` requests, `429 RATE_LIMIT_EXCEEDED` on the `11th`, and reset after `60s`.
- `test_concurrent_rate_limit_requests`: 8-thread concurrent burst (`15` requests -> `10` OK, `5` `429`).
- `test_unavailable_rate_limit_store_falls_back_gracefully`: Simulated `OperationalError` falls back to memory window and still enforces `429`.
- `test_independent_app_instances_share_rate_limit`: Two independent `create_app()` instances share one PostgreSQL `rate_limit_buckets` counter.
