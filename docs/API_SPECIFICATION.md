# SWIFTSHIP — API Specification

**Status:** Phase 2 (Health & Production Ingestion Endpoints Implemented)  
**OpenAPI Spec:** `/api/openapi.json`  
**Interactive Docs:** `/api/docs` (Swagger UI) and `/api/redoc`

---

## 1. Error Envelope

All error responses (`4xx` and `5xx`) return a consistent JSON structure:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed.",
    "details": [],
    "request_id": "550e8400-e29b-41d4-a716-446655440000"
  }
}
```

Every response also includes the `x-request-id` header for log correlation.

---

## 2. Implemented Endpoints (Phase 0)

### `GET /api/health` and `GET /api/v1/health`
Service liveness check.

**Response `200 OK`:**
```json
{
  "status": "ok",
  "service": "SWIFTSHIP",
  "version": "0.1.0",
  "environment": "development",
  "timestamp": "2026-12-30T06:30:00Z"
}
```

### `GET /api/health/db` and `GET /api/v1/health/db`
Executes `SELECT 1` against PostgreSQL using the configured `DATABASE_URL`.

**Response `200 OK`:**
```json
{
  "status": "ok",
  "database": "connected",
  "pool_mode": "serverless",
  "detail": "Database connection healthy.",
  "timestamp": "2026-12-30T06:30:00Z"
}
```

**Response `503 Service Unavailable`** (when `DATABASE_URL` is missing or unreachable):
```json
{
  "status": "unconfigured",
  "database": "unconfigured",
  "pool_mode": "serverless",
  "detail": "Missing required environment variable: DATABASE_URL...",
  "timestamp": "2026-12-30T06:30:00Z"
}
```

---

## 3. Implemented Ingestion Endpoints (Phase 2)

- `POST /api/v1/ingestion/upload` — Multipart upload (`source_system`, `file` CSV/JSON). Enforces size bounds (4 MB — safely below Vercel's 4.5 MB Function limit — and 10,000 rows), UTF-8, content-based format detection, SHA-256 batch idempotency, FX normalization to USD, and per-record quarantine. Requires `X-API-Key` when `ADMIN_API_KEY` is configured (mandatory in `production`).
- `POST /api/v1/ingestion/batches` — Programmatic JSON batch submission (`source_system`, `file_name`, `records`).
- `GET /api/v1/ingestion/batches` — Paginated batch history (`source_system`, `status`, `limit`, `offset`).
- `GET /api/v1/ingestion/batches/{batch_id}` — Detailed batch status, duration, and record counts.
- `GET /api/v1/ingestion/batches/{batch_id}/records` — Paginated `raw_records` lineage (`ingestion_status`, `limit`, `offset`).
- `GET /api/v1/ingestion/quarantine` — Paginated `quarantine_records` (`source_system`, `failure_code`, `resolution_status`, `batch_id`, `limit`, `offset`).
- `GET /api/v1/ingestion/health` — Ingestion subsystem health, supported sources, formats, and currencies.

---

## 4. Planned Endpoints (Phase 3+)

- `GET /api/v1/reconciliation/summary` — Server-computed exposure & match metrics
- `GET /api/v1/exceptions` — Paginated exception queue
- `PATCH /api/v1/exceptions/{id}` — State transitions with audit logging
- `GET /api/v1/diagnostics/quality` — Data quality & completeness checks
