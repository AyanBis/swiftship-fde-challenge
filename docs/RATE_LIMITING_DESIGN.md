# SWIFTSHIP — Serverless-Aware Rate Limiting Design

**Date:** 2026-12-31  
**Module:** `backend/app/core/security.py`, `backend/app/models/security.py`, `backend/alembic/versions/a1b2c3d4e5f6_release1_rate_limit_buckets.py`

---

## 1. Architecture Decision

On Vercel Functions, an in-memory dictionary (`_RATE_BUCKETS`) is scoped to a single warm Python container and cannot coordinate limits across concurrent instances or cold starts. Rather than introducing Redis or another external service, SWIFTSHIP uses **PostgreSQL-backed fixed-window rate-limit buckets (`rate_limit_buckets`)** for administrative mutations, paired with **Vercel WAF / platform protection** at the edge.

### Why PostgreSQL + Trusted Proxy Resolution
- **Zero new infrastructure:** Reuses the existing Supabase PostgreSQL connection (`NullPool` + PgBouncer transaction pooler).
- **Atomic concurrency safety:** Uses a single-statement `INSERT ... ON CONFLICT (bucket_key) DO UPDATE ... RETURNING request_count` so independent FastAPI instances and concurrent requests share exact counters without race conditions.
- **Route-group tiers:**
  - `/api/v1/reconciliation/run`: `10` requests / `60s` (`reconcile`)
  - `/api/v1/ingestion/*`: `30` requests / `60s` (`ingestion`)
  - Other mutating endpoints (`PATCH /exceptions/{id}/status`, etc.): `60` requests / `60s` (`mutation`)

---

## 2. Trusted Proxy Origin & Privacy Controls

1. **Trusted Proxy Guard (`resolve_client_ip`):**
   - Only when `settings.is_vercel` or `TRUST_PROXY_HEADERS=true` is enabled does the backend inspect `X-Vercel-Forwarded-For` -> `X-Real-IP` -> `X-Forwarded-For` (taking the client IP hop).
   - Outside trusted proxies, client-supplied `X-Forwarded-For` headers are **ignored** and `request.client.host` is used directly, preventing header-spoofing bypasses.
2. **Privacy-Preserving Bucket Keys (`hash_bucket_key`):**
   - Keys are `SHA-256(f"{route_group}:{client_ip}")`. Raw IP addresses, `X-API-Key` values, and request payloads are never persisted in `rate_limit_buckets`.
3. **Fail-Closed Auth First:**
   - `ADMIN_API_KEY` verification (`require_mutation_access`) always executes **before** rate limiting, returning `503 AUTH_UNCONFIGURED` (if missing in production) or `401 UNAUTHORIZED`.

---

## 3. Unavailable Store Behavior

If `rate_limit_buckets` is unreachable (e.g., transient DB outage or prior to applying migration `a1b2c3d4e5f6` on an existing database):
- `enforce_rate_limit()` catches `SQLAlchemyError`, logs a structured warning (`Shared rate-limit store unavailable; falling back to per-instance memory window`), and **gracefully falls back** to the per-instance `_RATE_BUCKETS` sliding window.
- Administrative endpoints remain available to authenticated operators without returning `500`, while authentication remains strictly fail-closed.

---

## 4. Verification (`backend/tests/test_rate_limiting.py`)

- `test_proxy_header_handling`: Verifies forwarded headers are ignored when untrusted and `X-Vercel-Forwarded-For` / `X-Forwarded-For` are honored when trusted.
- `test_rate_limit_threshold_and_window_reset`: Verifies `10` allowed `/reconciliation/run` requests, `429 RATE_LIMIT_EXCEEDED` on the `11th`, and reset after `60s`.
- `test_concurrent_rate_limit_requests`: 8-thread concurrent burst (`15` requests -> `10` OK, `5` `429`).
- `test_unavailable_rate_limit_store_falls_back_gracefully`: Simulated `OperationalError` falls back to memory window and still enforces `429`.
- `test_independent_app_instances_share_rate_limit`: Two independent `create_app()` instances share one PostgreSQL `rate_limit_buckets` counter.
