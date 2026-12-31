# SWIFTSHIP — Release 2 Milestone 1 Performance Comparison

**Environment:** Apple M5 (10 cores), `24.0 GB` RAM, `PostgreSQL 16.14`, `SQLAlchemy 2.0.36`, Python `3.12.7`  
**Methodology:** Isolated local PostgreSQL (`swiftship_m1_bench`), no `tracemalloc` during primary latency measurements (`5` repetitions for `100`-order baseline).

---

## Before vs. After Comparison

| Scale | Metric | Before M1 | After M1 | Improvement |
|---|---|---:|---:|---|
| **100 Orders** (`48` exc) | Cold Recon | `75.55 ms` / `285q` | `32.08 ms` / `19q` | **`2.35x` faster / `15x` fewer queries** |
| **100 Orders** (`48` exc) | Warm Recon | `26.52 ms` / `65q` | `11.77 ms` / `17q` | **`2.25x` faster / `3.8x` fewer queries** |
| **100 Orders** | Financial Summary | `3.92 ms` / `10q` | `3.00 ms` / `7q` | `1.31x` faster / `3` fewer queries |
| **100 Orders** | Control Tower | `3.15 ms` / `9q` | `2.90 ms` / `7q` | `2` fewer queries |
| **1,000 Orders** (`967` exc) | Cold Recon | `1,537.4 ms` / `5,619q` | `467.5 ms` / `19q` | **`3.29x` faster / `295x` fewer queries** |
| **1,000 Orders** (`967` exc) | Warm Recon | `446.6 ms` / `984q` | `73.9 ms` / `17q` | **`6.04x` faster / `57.9x` fewer queries** |
| **1,000 Orders** | Financial Summary | `26.2 ms` | `4.3 ms` | **`6.09x` faster** |
| **10,000 Orders** (`9,667` exc) | Cold Recon | `15,912.4 ms` / `56,019q` | `5,111.7 ms` / `25q` | **`3.11x` faster / `2,240x` fewer queries** |
| **10,000 Orders** (`9,667` exc) | Warm Recon | `3,680.6 ms` / `9,684q` | `866.3 ms` / `17q` | **`4.25x` faster / `569x` fewer queries** |
| **10,000 Orders** | Financial Summary | `272.1 ms` | `24.8 ms` | **`10.97x` faster** |
| **10,000 Orders** | Filtered `EXPLAIN` (`DHL`, `LIMIT 50`) | `1.532 ms` (`871` buf) | `0.035 ms` (`15` buf) | **`43.8x` faster / `58x` fewer buffers** |
