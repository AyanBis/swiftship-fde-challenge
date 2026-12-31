# SWIFTSHIP — Release 2 Performance Baseline

**Audit Date:** 2026-12-31  
**Branch / HEAD:** `feat/release-2-performance-architecture` (`582359e0950e72a3d97daf3454c3318026b491ca`)

---

## 1. Benchmark Environment

- **Hardware:** Apple M5 (10 cores), `24.0 GB` RAM, `macOS-27.2.1-arm64`
- **Python:** `3.12.7` (FastAPI `0.170.8`, SQLAlchemy `2.0.36`, psycopg `3.2.3`)
- **Node.js:** `v24.8.0` (Next.js `15.5.31`)
- **Database:** Isolated Docker `PostgreSQL 16.14` (`swiftship_r2_bench`), `QueuePool` locally
- **Methodology:** `1` warm-up + `5` measured repetitions for summaries; `5` full reset+seed+run cycles for reconciliation; `tracemalloc` active during cold reconciliation & ingestion (note: `tracemalloc` adds ~2.3x Python instrumentation overhead to wall time).

---

## 2. 100-Order Historical Reference Dataset Baseline

| Operation | Historical Baseline | Measured Median (5 runs) | Measured Max | CPU Median | Peak Memory | SQL Queries |
|---|---|---|---|---|---|---|
| Reconciliation (Cold, 48 exc) | `78.47 ms` / `285q` | `183.63 ms` (with `tracemalloc`) / `75.55 ms` (no `tracemalloc`) | `193.40 ms` | `133.68 ms` | `2.16 MB` | `285` |
| Reconciliation (Warm, 0 new) | `19.68 ms` / `65q` | `26.52 ms` | `27.58 ms` | `14.62 ms` | — | `65` |
| Financial Summary | `3.07 ms` / `10q` | `3.92 ms` | `5.17 ms` | — | — | `10` |
| Control Tower | `4.85 ms` / `9q` | `3.15 ms` | `3.54 ms` | — | — | `9` |
| `GET /exceptions?limit=50` | `~53 KB` | `27.58 ms` | — | — | — | `3` |

- **Exception List Payload Breakdown (`48` items):** `53,189 B` total; `evidence_json` accounts for `14,297 B` (`26.9%` of response).

---

## 3. Scale & Ingestion Benchmarks (Synthetic Data)

### Ingestion Throughput (`ingest_source_bytes`, ERP CSV with ~92% valid / ~8% quarantined)
| Rows | Wall Time | Throughput | SQL Queries | Queries / Row |
|---|---|---|---|---|
| `100` | `205.05 ms` | `487.7 rows/s` | `725` | `7.25` |
| `1,000` | `2,677.85 ms` | `373.4 rows/s` | `7,111` | `7.11` |

### Reconciliation & Summaries at Scale (`1,000` & `10,000` Orders)
| Scale (Orders / Events / Invoices / Exc) | Recon Cold | Recon Warm | Financial Summary | Control Tower |
|---|---|---|---|---|
| `100` / `285` / `99` / `48` | `75.55 ms` (`285q`) | `26.52 ms` (`65q`) | `3.92 ms` (`10q`) | `3.15 ms` (`9q`) |
| `1,000` / `3,000` / `1,000` / `967` | `1,537.4 ms` (`5,619q`) | `446.6 ms` (`984q`) | `26.2 ms` (`10q`) | `7.2 ms` (`9q`) |
| `10,000` / `30,000` / `10,000` / `9,667` | `15,912.4 ms` (`56,019q`) | `3,680.6 ms` (`9,684q`) | `272.1 ms` (`10q`) | `17.3 ms` (`9q`) |

### `EXPLAIN (ANALYZE, BUFFERS)` at `10,000` Orders (`9,667` Exceptions)
- `SELECT * FROM exceptions WHERE carrier_code = 'DHL' ORDER BY detected_at DESC LIMIT 50`: `Bitmap Index Scan on ix_exceptions_carrier_code` + `top-N heapsort (75 kB)` in **`1.532 ms`** (`871` shared buffer hits).
- `SELECT exception_category, count(*) FROM exceptions GROUP BY exception_category`: `HashAggregate` + `Seq Scan` in **`2.246 ms`**.
- `SELECT e.exception_category, sum(f.exposure_amount) FROM financial_impacts f JOIN exceptions e ON e.id = f.exception_id GROUP BY e.exception_category`: `Hash Join` + `HashAggregate` in **`4.271 ms`** (vs **`272.1 ms`** in Python `build_financial_summary()`).
