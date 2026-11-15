# Invoice Locator

**Enterprise-Ready Local Invoice Search & Indexing System for Windows 10 & 11**

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-lightgrey.svg)](https://www.microsoft.com/windows/)
[![UI](https://img.shields.io/badge/GUI-PySide6%20(Qt6)-green.svg)](https://wiki.qt.io/Qt_for_Python)
[![Storage](https://img.shields.io/badge/persistence-SQLite%20(WAL)-blueviolet.svg)](https://www.sqlite.org/)
[![License](https://img.shields.io/badge/license-Enterprise-blue.svg)]()

---

## 1. Product Overview

In large corporate accounting, procurement, and logistics departments, invoice documents are regularly saved across deeply nested directory structures containing hundreds of thousands of PDF and Excel files. Finding an invoice when given only an invoice number or partial filename traditionally involves tedious manual folder navigation or sluggish Windows Search indexing.

**Invoice Locator** eliminates this friction with a high-performance local desktop utility built on the core principle:

> **Index once. Search instantly. Synchronize intelligently.**

The application indexes filename metadata, extensions, and exact directory paths without ever opening, reading, or modifying original files. Search queries over 100,000+ files resolve in under **30 milliseconds** directly from local SQLite B-Tree indexes.

---

## 2. Key Capabilities

- **Deep Recursive Traversal**: Iteratively discovers invoices across 20+ folder levels using `os.scandir()` without memory bloat or recursion stack overflow.
- **Supported File Types**: Automatically indexes PDF (`.pdf`) and Excel workbooks (`.xlsx`, `.xls`, `.xlsm`) with case-insensitive matching.
- **Ranked Instant Search**:
  1. Exact full filename match (e.g. `INV-2026-001.pdf`)
  2. Exact invoice number / stem match (e.g. `INV-2026-001`)
  3. Prefix match (e.g. `INV-2026%`)
  4. Contains match (e.g. `%2026-001%`)
- **Duplicate Retention**: If identical invoice numbers exist across multiple departments or folders, all physical files are preserved and displayed.
- **Native Windows Integration**:
  - One-click **Copy Path** to clipboard.
  - **Reveal in Windows Explorer** (`/select,"<path>"` invoked securely without `shell=True`).
  - Open file directly in default application (Adobe Acrobat, Microsoft Excel).
- **Hybrid Synchronization**: Real-time `watchdog` monitoring coalesces and debounces filesystem events (200ms window) to keep the index up to date without manual re-scanning.
- **Data Integrity & Crash Safety**: Interrupted scans never delete unvisited database records. Unvisited files are only reconciled after a 100% verified scan run.
- **Enterprise Security**: 100% local-first. Zero cloud communication, zero telemetry, zero document modification.

---

## 3. Architecture & Thread Ownership

```text
+-------------------------------------------------------------+
|               PySide6 Modern Desktop Interface              |
|  - Search View (Instant debounced input, type filters)      |
|  - Folders View (Manage parent roots, on-demand re-index)    |
|  - Dashboard View (Real-time telemetry, storage metrics)     |
|  - Settings View (Batch sizing, exclusions, database paths)  |
+------------------------------+------------------------------+
                               | Signals / Slots
+------------------------------v------------------------------+
|                     Background Workers                      |
|  - SearchWorker (Non-blocking asynchronous queries)         |
|  - IndexingWorker (Streaming scandir batches via QThread)   |
|  - SynchronizationWorker (Debounced watchdog processor)    |
+------------------------------+------------------------------+
                               |
+------------------------------v------------------------------+
|                    Application Services                     |
|  - SearchService | IndexingService | SynchronizationService  |
|  - RootManagementService | FileAccessService | Maintenance   |
+------------------------------+------------------------------+
                               |
+------------------------------v------------------------------+
|             Persistence Layer (SQLite with WAL)             |
|  - Single-Writer Thread (Serialized, deadlock-free writes)   |
|  - Independent Readers (PRAGMA query_only = ON)             |
|  - B-Tree Exact & Stem Indexes (Sub-30ms retrieval)         |
+-------------------------------------------------------------+
```

---

## 4. Empirical Performance Benchmarks

Tested on **Windows 11 (28 Cores, NVMe SSD, Python 3.14.7)**:

| Metric | Target | Actual Measured Result |
|---|---|---|
| **Files Indexed** | 100,000 files | **99,991 files** |
| **Total Indexing Time** | < 20.0 seconds | **5.41 seconds** |
| **Throughput** | > 5,000 files/sec | **18,482.0 files/second** |
| **Database File Size** | < 50.0 MB | **41.61 MB** |
| **WAL File Size** | Compact | **7.83 MB** |
| **Peak Memory (RSS)** | < 120.0 MB | **80.5 MB** |
| **Exact Search P50 Latency** | < 100.0 ms | **28.32 ms** |
| **Exact Search P95 Latency** | < 100.0 ms | **33.16 ms** |
| **Prefix Search P50 Latency** | < 100.0 ms | **27.06 ms** |
| **Duplicate Query Response** | Instant | **26.80 ms** |

---

## 5. Getting Started

### Prerequisites
- Windows 10 or 11 (64-bit)
- Python 3.10+ (or use the packaged standalone `.exe`)

### Setup Environment
```powershell
# Clone or navigate to the repository
cd "C:\Users\Mudit Joshi\Desktop\Projects\file_locator"

# Install dependencies
python -m pip install -r requirements.txt
# (or python -m pip install PySide6 watchdog pytest psutil pyinstaller)
```

### Launch Application
```powershell
python -m app.main
```

---

## 6. Verification and Benchmarking

```powershell
# Run the complete automated test suite (24 unit, database, filesystem & performance tests)
python -m pytest

# Run the 14-step End-to-End Verification Suite
python scripts/verify_e2e.py

# Run the 100,000-file benchmark
python scripts/run_benchmarks.py --count 100000 --batch 1000

# Benchmark different SQLite batch sizes (500, 1000, 2000, 5000)
python scripts/compare_batch_sizes.py
```

---

## 7. Standalone Windows Executable Build

To package a standalone `.exe` that runs without requiring Python to be installed:
```powershell
python scripts/build_executable.py
```
The compiled application will be generated in:
`dist\InvoiceLocator\InvoiceLocator.exe`

---

## 8. Keyboard Shortcuts

| Shortcut | Description |
|---|---|
| `Ctrl + F` | Switch to Search tab and focus the search box |
| `Enter` | Reveal highlighted invoice in Windows Explorer |
| `Ctrl + C` | Copy full absolute path of selected invoice |
| `Esc` | Clear search input |
