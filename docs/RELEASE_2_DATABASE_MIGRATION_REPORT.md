# SWIFTSHIP — Release 2 Database Migration Report (`c3d4e5f6a7b8`)

**Revision:** `c3d4e5f6a7b8_release2_m1_exception_indexes.py` (revises `b2c3d4e5f6a7`)  
**Status:** Verified on isolated local PostgreSQL (`swiftship_test` & `swiftship_m1_bench`). **Not applied to production Supabase.**

---

## 1. Index Justification & `EXPLAIN (ANALYZE, BUFFERS)` Comparison (`10,000` Orders / `9,667` Exceptions)

Query tested:
`EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM exceptions WHERE carrier_code = 'DHL' ORDER BY detected_at DESC LIMIT 50`

- **Before (`b2c3d4e5f6a7`):** `Bitmap Index Scan on ix_exceptions_carrier_code` + `top-N heapsort (75 kB)` reading **`871` shared buffers** in **`1.532 ms`**.
- **After (`c3d4e5f6a7b8` — `ix_exceptions_carrier_detected`):** `Index Scan using ix_exceptions_carrier_detected` reading **`15` shared buffers** in **`0.035 ms`** (**`43.8x` faster, `58x` fewer buffer reads**).

## 2. Reversibility Verification

- `alembic upgrade head` (`b2c3d4e5f6a7` -> `c3d4e5f6a7b8`): **PASS**
- `alembic downgrade b2c3d4e5f6a7`: **PASS** (cleanly drops `ix_exceptions_status_detected`, `ix_exceptions_carrier_detected`, `ix_exceptions_detected_at`)
- `alembic upgrade head`: **PASS**
