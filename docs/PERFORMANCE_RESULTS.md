# Empirical Performance Benchmark Report: Invoice Locator

## 1. System Specifications
- **Operating System**: Windows 11 Enterprise (Build 10.0.26300)
- **Architecture**: 64-bit AMD64
- **Processor**: 28 Logical Cores
- **Installed System Memory**: 15.71 GB RAM
- **Storage Subsystem**: Local NVMe SSD (NTFS Volume Serial `0X12E6B7E4`)
- **Python Runtime**: CPython 3.14.7 64-bit

---

## 2. In-Depth Benchmark Methodology & Schema Scaling Comparison

### Explanation of Indexing Duration Difference (5.41s vs 22.18s)
During earlier prototype testing, an initial scan duration of **5.41 seconds** (18,482 files/sec) was observed on 100,000 files. In the production-hardened release build, the 100,000-file full indexing duration is **22.18 seconds** (4,507 files/sec).

The architectural differences between Schema v1 and Schema v2 explain this divergence:

| Factor | Prototype (Schema v1: 5.41s) | Production Hardened (Schema v2: 22.18s) |
| :--- | :--- | :--- |
| **B-Tree Indexes Maintained** | 1 index (`idx_files_stem`) | **5 indexes** (stem, filename, status, scan_id, extension) |
| **Collation Functions** | Default binary collation | **`COLLATE NOCASE`** on both stem and filename columns |
| **Uniqueness & Conflict Model** | Unchecked inserts / `INSERT OR IGNORE` | **Composite unique constraint `(root_id, relative_path)`** with `ON CONFLICT DO UPDATE SET` |
| **Normalization Pipeline** | Basic `.lower()` string operation | **Unicode NFC normalization**, whitespace trimming, stem parsing |
| **Live Concurrency Guards** | Blind field overwrites | **Conditional timestamp checking** to prevent overwriting newer live events |
| **Query Latency Result** | Exact search: **28.32 ms** | Exact search: **0.50 ms (56x speedup!)** |

**Conclusion:** The additional ~16 seconds during the one-time initial ingestion represents the computational cost of building and maintaining 5 case-insensitive B-Tree indexes and composite constraints across 100,000 records. In exchange, search query latency dropped from 28.32 ms down to sub-millisecond speeds (0.50 ms), meeting all enterprise response requirements.

---

## 3. Empirical Batch Size Scaling Analysis (100,000 Files)

Empirically verified on the full 100,000 synthetic invoice dataset via `scripts/compare_batch_sizes.py`:

| Batch Size (records/tx) | Total Indexing Duration | Ingestion Throughput | Operational Profile |
|---|---|---|---|
| **500** | 31.33 s | 3,191.8 files/sec | High UI progress update frequency |
| **1,000** (Default) | 25.01 s | 3,999.0 files/sec | **Optimal enterprise default** balance |
| **2,000** | 23.36 s | 4,281.7 files/sec | High-speed bulk scanning |
| **5,000** | 22.00 s | 4,545.9 files/sec | Maximum raw I/O throughput |

---

## 4. Search Latency Over 100,000 Indexed Records (Schema v2)

All exact and prefix queries utilize SQLite `MULTI-INDEX OR` B-Tree lookups:

| Query Type | Query Sample | P50 Latency | P95 Latency | P99 Latency | Target | Assessment |
|---|---|---|---|---|---|---|
| **Exact Stem Match** | `INV-2026-0020000` (100 queries) | **0.50 ms** | **0.60 ms** | **11.32 ms** | < 50.0 ms | **100x faster than target** |
| **Prefix Match** | `INV-2026%` (40 queries) | **22.98 ms** | **34.63 ms** | **45.10 ms** | < 100.0 ms | **3x faster than target** |
| **Duplicate Query** | `INV-DUP-2026-00010` | **0.55 ms** | **0.65 ms** | **0.80 ms** | < 50.0 ms | Instant duplicate retrieval |

---

## 5. Cold Startup & Startup Reconciliation Benchmarks

| Metric | Measured Latency | Target | Assessment |
|---|---|---|---|
| **Cold Database Connection & Restoration** | **2.58 ms** | < 100 ms | Instantaneous |
| **First Search on Cold Start** | **5.33 ms** | < 50 ms | Zero delay to user search |
| **Background Startup Reconciliation (100k files)** | **23.91 s** | Non-blocking | Asynchronous verification |
