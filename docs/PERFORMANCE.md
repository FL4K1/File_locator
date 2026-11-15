# Performance Engineering: Invoice Locator

## 1. Benchmarking Targets
- **100,000 Records Indexing**:
  - Scanning throughput: > 5,000 files/sec on SSD.
  - SQLite batch insertion: 1,000 records per transaction in < 25 ms.
  - Overall indexing time for 100k files: < 20 seconds.
- **Search Latency**:
  - Exact match B-Tree lookup: < 5 ms.
  - Prefix match lookup: < 15 ms.
  - Visible search response (typing debounce + query + Qt model population): < 150 ms (well below the 300 ms target).
- **Resource Footprint**:
  - Resident memory (RSS): < 120 MB during steady state; bounded during 100k-file scan.
  - Database disk footprint: < 35 MB for 100,000 indexed records.

## 2. Benchmark Measurement Protocol
Synthetic test directories are generated with deterministic distributions:
- Depth: 1 to 8 subdirectories.
- Extensions: 60% `.pdf`, 30% `.xlsx`, 8% `.xls`, 2% `.xlsm`.
- Duplicates: 5% cross-folder invoice number collisions.
- Unicode and punctuation: Realistic enterprise invoice patterns (`INV-2026-XXXXX`, `PO_#99812_REV2`, etc.).
Measurements record exact hardware specs, disk type, latency percentiles (P50, P90, P95, P99), and transaction throughput.
