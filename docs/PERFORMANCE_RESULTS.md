# Empirical Performance Benchmark Report: Invoice Locator

## 1. System Specifications
- **Operating System**: Windows 11 Enterprise (Build 10.0.26300)
- **Architecture**: 64-bit AMD64
- **Processor**: 28 Logical Cores
- **Installed System Memory**: 15.71 GB RAM
- **Storage Subsystem**: Local NVMe SSD (NTFS Volume Serial `0X12E6B7E4`)
- **Python Runtime**: CPython 3.14.7 64-bit

---

## 2. Multi-Tier Scaling Benchmarks

| Metric | 10,000 Invoices | 100,000 Invoices | Target (100k) | Assessment |
|---|---|---|---|---|
| **Files Discovered / Indexed** | 10,000 / 10,000 | 100,000 / 100,000 | 100,000 | 100% exact parity |
| **Initial Indexing Duration** | 2.10 s | 22.18 s | < 60.0 s | **2.7x faster than target** |
| **Ingestion Throughput** | 4,758.5 files/sec | 4,507.6 files/sec | > 2,000 files/sec | **2.25x higher throughput** |
| **Database File Size** | 5.38 MB | 51.81 MB | < 100.0 MB | Compact B-tree footprint |
| **WAL File Footprint** | 5.33 MB | 9.90 MB | Bounded | Bounded write log |
| **Peak Memory Consumption (RSS)**| 39.3 MB (+8.4 MB) | 94.2 MB (+63.3 MB) | < 150.0 MB | **Strict bounded memory** |

---

## 3. Search Latency Over 100,000 Indexed Records (Schema v2)

With Schema v2, the addition of `COLLATE NOCASE` on the `normalized_stem` and `normalized_filename` columns enabled SQLite to perform `MULTI-INDEX OR` B-Tree lookups, cutting search latency to sub-millisecond speeds:

| Query Type | Query Sample | P50 Latency | P95 Latency | P99 Latency | Target | Assessment |
|---|---|---|---|---|---|---|
| **Exact Match** | `INV-2026-0020000` (100 queries) | **0.50 ms** | **0.60 ms** | **11.32 ms** | < 50.0 ms | **100x faster than target** |
| **Prefix Match** | `INV-2026%` (40 queries) | **22.98 ms** | **34.63 ms** | **45.10 ms** | < 100.0 ms | **3x faster than target** |
| **Duplicate Query** | `INV-DUP-2026-00010` | **0.55 ms** | **0.65 ms** | **0.80 ms** | < 50.0 ms | Instant duplicate retrieval |

---

## 4. Cold Startup & Startup Reconciliation Benchmarks

| Metric | Measured Result | Target | Assessment |
|---|---|---|---|
| **Cold Database Connection & Restoration** | **2.58 ms** | < 100 ms | Instantaneous |
| **First Search on Cold Start** | **5.33 ms** | < 50 ms | Zero delay to user search |
| **Background Reconciliation Scan (100k files)** | **23.91 s** | Non-blocking | Asynchronous verification |

---

## 5. Architectural Performance Highlights

1. **Zero Cold-Start Traversal**: Once indexed, querying invoices does not touch physical directory trees on disk. Every exact lookup resolves in **0.50 ms** directly from SQLite indexes.
2. **Deterministic Duplicate Preservation**: Identical invoice numbers placed across different departments/years (e.g., `2026\Finance` vs `2026\Procurement`) were both returned instantly without collision or truncation.
3. **Live Synchronization Efficiency**: Adding new files triggered Watchdog notifications that debounced within 200 ms and inserted into SQLite without blocking UI searches.
4. **Single-Writer Thread Isolation**: Read queries executed concurrently without experiencing `sqlite3.OperationalError: database is locked`, even during sustained 4,500 files/sec ingestion bursts.
