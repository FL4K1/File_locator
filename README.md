<div align="center">

# ⚡ Invoice Locator

**High-Throughput, Local-First Windows Desktop Search Engine, Real-Time File Indexer & Batch Excel Extractor**

*Index once. Search in sub-millisecond latency. Synchronize intelligently.*

[![Windows CI](https://github.com/FL4K1/File_locator/actions/workflows/ci.yml/badge.svg)](https://github.com/FL4K1/File_locator/actions/workflows/ci.yml)
[![Tests](https://img.shields.io/badge/tests-52%2F52%20passed-22c55e.svg)](docs/proof_of_work/VERIFICATION_REPORT.md)
[![E2E Suite](https://img.shields.io/badge/E2E%20checks-14%2F14%20passed-22c55e.svg)](docs/proof_of_work/VERIFICATION_REPORT.md#2-14-step-end-to-end-integration-suite)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab.svg)](https://www.python.org/)
[![UI](https://img.shields.io/badge/GUI-PySide6%20(Qt6)-41cd52.svg)](https://wiki.qt.io/Qt_for_Python)
[![Storage](https://img.shields.io/badge/persistence-SQLite%20WAL%20B--Trees-003b57.svg)](https://www.sqlite.org/wal.html)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078d4.svg)](https://www.microsoft.com/windows/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[Overview](#1-problem--solution) •
[UI Showcase](#2-ui-showcase) •
[Engineering Highlights](#3-core-engineering-highlights) •
[Architecture](#4-architecture--concurrency-model) •
[Proof of Work & Benchmarks](#5-verified-proof-of-work--benchmarks) •
[Quick Start](#6-getting-started) •
[Documentation](#8-documentation-index)

</div>

---

## 1. Problem & Solution

In accounting, procurement, and logistics workflows, invoices (`.pdf`, `.xlsx`, `.xls`, `.xlsm`) are scattered across deeply nested corporate folder trees containing **100,000+ documents**. Locating an invoice by partial ID, navigating duplicates across departments, or pulling dozens of audit documents requested in a spreadsheet becomes slow and error-prone with manual traversal or sluggish OS search.

**Invoice Locator** solves this with a **100% local-first desktop engine** engineered for speed, safety, and zero cloud exposure:
- **Sub-Millisecond Search over 100K+ Files:** Ranked exact, prefix, substring, and typo-resilient multi-token queries powered by `COLLATE NOCASE` SQLite B-Tree indexes (`MULTI-INDEX OR`, **0.52 ms P50** exact lookup on 100,000 indexed files).
- **Zero-Touch Document Safety:** Indexes only filename metadata, timestamps, NTFS identity, and relative paths using iterative `os.scandir()` — original invoice files are **never opened, parsed, or modified**.
- **Automated Batch Extraction from Excel Manifests:** Reads `.xlsx` request manifests, resolves matching PDF/Excel invoices, handles filename conflicts (`Rename`, `Skip`, `Overwrite`), copies matched files, and generates a styled two-sheet Excel audit workbook.
- **Resilient Live Windows Synchronization:** Real-time `watchdog` monitoring coalesces event bursts (200 ms window), recovers automatically from Win32 `ERROR_NOTIFY_ENUM_DIR` (WinError 1022) buffer overflows, canonicalizes Windows 8.3 short paths (`GetLongPathNameW`), and guarantees crash-safe reconciliation.

---

## 2. UI Showcase

| Instant Ranked Search (`0.9 ms` query latency) | Batch Excel Manifest Extraction |
| :---: | :---: |
| ![Search View](docs/assets/01_search_view.png) | ![Batch Extraction View](docs/assets/02_batch_extraction.png) |

| Monitored NTFS Directories & Live Sync State | System Health & WAL Maintenance Dashboard |
| :---: | :---: |
| ![Monitored Folders View](docs/assets/03_monitored_folders.png) | ![Dashboard View](docs/assets/04_dashboard_health.png) |

<details>
<summary><b>View System Settings & Storage Configuration</b></summary>

![System Settings View](docs/assets/05_settings_view.png)

</details>

---

## 3. Core Engineering Highlights

### 🔍 Ranked Multi-Tier Search Engine
Queries resolve via SQLite's `MULTI-INDEX OR` B-Tree optimizer without full-table scans on exact and prefix modes, ordered deterministically:
1. **Exact Filename Match** (e.g., `INV-2026-00421.pdf`)
2. **Exact Stem / Invoice Number Match** (e.g., `INV-2026-00421` matching both `.pdf` and `.xlsx`)
3. **Prefix Match** (e.g., `INV-2026-0042%` via B-Tree range scans)
4. **Substring & Resilient Multi-Token Fallback** (handles non-contiguous terms and single-token typos in multi-word queries)
- **Duplicate Retention:** Preserves and displays every physical copy when the same invoice ID exists across multiple folders or file formats.

### 📊 Batch Invoice Extraction Pipeline
- **Flexible Manifest Ingestion:** Parses `.xlsx` spreadsheets using case-insensitive column aliases (`Invoice Name`, `Invoice Number`, `File Type`, `Match Mode`, `Priority`).
- **Priority & Conflict Control:** Supports `all`, `first`, `newest`, and `largest` candidate selection along with `RENAME` (`invoice (1).pdf`), `SKIP`, and `OVERWRITE` copy strategies.
- **Executive Audit Output:** Produces a formatted `.xlsx` report appending 11 audit columns (`Extraction Status`, `Files Copied`, `Match Type`, `Source Paths`, `Target Paths`, timestamps, errors) alongside an **`Extraction Summary`** sheet.

### 🛡️ Windows Systems & Concurrency Hardening
- **Win32 Single-Instance Mutex:** `CreateMutexW("Local\\InvoiceLocator_SingleInstance_Mutex")` prevents duplicate GUI windows and restores the active window (`FindWindowW` / `SetForegroundWindow`), with `--allow-multiple-instances` override for automation.
- **WinAPI Overflow Recovery (`WinError 1022`):** Hooks `watchdog.observers.winapi.DirectoryChangeReader._run_inner` to trap `ERROR_NOTIFY_ENUM_DIR`, transition the affected root to `NEEDS_RECONCILIATION`, and trigger an asynchronous recovery scan without crashing the observer thread.
- **8.3 Short-Path Canonicalization & Sibling Boundary Guard:** Uses Win32 `GetLongPathNameW` via `ctypes` (walking up ancestor trees for deleted/staged paths) and strict separator checking (`is_same_or_child_path`) so `C:\Invoices` never collides with `C:\Invoices_Archive`.
- **Deadlock-Free SQLite WAL Persistence:** All mutations serialize through a bounded FIFO queue on a dedicated `DBWriterThread` (`BEGIN IMMEDIATE`), while reads execute concurrently on independent `PRAGMA query_only = ON` connections.
- **Crash-Safe Scan Reconciliation:** Interrupted or errored scans never delete unvisited records; `delete_missing_files_for_scan()` runs only after verified scan completion and physically checks `os.path.exists()` before purging.

---

## 4. Architecture & Concurrency Model

```mermaid
flowchart TD
    UI["PySide6 Desktop UI (Main Thread)<br/>Search • Batch Extract • Monitored Folders • Dashboard • Settings"]
    WRK["Background QThread Workers<br/>IndexingWorker • ExtractionWorker • StartupReconcile"]
    SVC["Application Services<br/>SearchService • IndexingService • ExtractionService<br/>SynchronizationService • RootManagement • Maintenance"]
    FS["Filesystem & Win32 Layer<br/>Iterative os.scandir • Watchdog + 200ms Debouncer<br/>GetLongPathNameW • WinError 1022 Recovery • FileCopier"]
    DB["SQLite Persistence (WAL Mode)<br/>Single DBWriterThread FIFO Queue (BEGIN IMMEDIATE)<br/>Concurrent Readers (PRAGMA query_only = ON) + 8 B-Tree Indexes"]

    UI -->|Signals / Slots| WRK
    UI -->|Sub-ms Read Queries| SVC
    WRK --> SVC
    SVC --> FS
    SVC --> DB
```

---

## 5. Verified Proof of Work & Benchmarks

> Full raw command outputs, SQLite `EXPLAIN QUERY PLAN` trees, clean-machine upgrade logs, and batch extraction audit traces are documented in **[VERIFICATION_REPORT.md](docs/proof_of_work/VERIFICATION_REPORT.md)**.

### Verification Matrix (Executed `2026-12-06`)

| Verification Gate | Command | Scope & Assertion Summary | Status |
| :--- | :--- | :--- | :---: |
| **Automated Regression Suite** | `python -m pytest -v` | Unit, DB WAL & multiprocess safety, Excel extraction, filesystem identity, Win32 buffer overflow, 8.3 canonicalization, sync & performance | **52 / 52 PASSED** (`19.65s`) |
| **End-to-End Integration** | `python scripts/verify_e2e.py` | Nested directories, duplicate PDF+XLSX ranking, Explorer reveal check, live Watchdog add/delete sync, cold restart persistence | **14 / 14 PASSED** |
| **Clean-Machine `.exe` & Upgrade** | `python scripts/verify_clean_packaging.py` | Python stripped from `PATH`; frozen `InvoiceLocator.exe` (`247` files, `166.09 MB`) cold-boots DB in clean `%LOCALAPPDATA%` & survives in-place upgrade | **9 / 9 PASSED** |
| **SQLite Query Optimizer** | `EXPLAIN QUERY PLAN` | Exact & Prefix searches hit `MULTI-INDEX OR` across `idx_files_filename` & `idx_files_stem` | **0 Table Scans** |

### Empirical 100,000-File Scale Benchmarks

Measured on **Windows 11 (Build 10.0.26300), 28 Logical Cores, 15.71 GB RAM, NVMe SSD, Python 3.14.7** via `python scripts/run_benchmarks.py --count 100000 --batch 1000`:

| Metric | Measured Result (Schema v2 — 8 B-Tree Indexes) | Target |
| :--- | :---: | :---: |
| **Dataset Indexed** | **100,000 files** (`batch_size = 1000`) | 100,000 files |
| **Full Scan + Ingestion Duration** | **38.65 s** (`2,587.4 files/sec`) | < 45 s |
| **Exact Search Latency (100 queries)** | **P50: 0.52 ms** \| **P95: 0.66 ms** \| **P99: 15.22 ms** | < 50.0 ms |
| **Prefix Search Latency (40 queries)** | **P50: 9.29 ms** \| **P95: 84.46 ms** | < 100.0 ms |
| **Cold DB Restoration / First Search** | **3.76 ms** restore \| **9.75 ms** first query | < 100.0 ms |
| **Background Startup Reconciliation** | **35.74 s** (`100,000` files verified) | Non-blocking |
| **Resident Memory Footprint (RSS)** | **93.3 MB** (`+60.8 MB` delta from `32.5 MB` baseline) | < 120.0 MB |
| **Database / WAL Size** | **51.81 MB** DB \| **9.20 MB** WAL | Compact |

<details>
<summary><b>Schema v1 → Schema v2 Optimization Trade-off (56x Search Speedup)</b></summary>

Expanding from Schema v1 (1 binary B-Tree index) to Schema v2 (`COLLATE NOCASE` indexes across `normalized_stem`, `normalized_filename`, composite search `(root_id, normalized_stem, extension)`, NTFS identity, relative path, and conditional `ON CONFLICT DO UPDATE` timestamp guards) traded extra one-time ingestion work for **~56× faster exact search latency** (from **28.32 ms** down to **0.50–0.52 ms P50**). See [PERFORMANCE_RESULTS.md](docs/PERFORMANCE_RESULTS.md) for the full batch-size scaling matrix (`500` to `5,000`).

</details>

---

## 6. Getting Started

### Prerequisites
- **OS:** Windows 10 (Build 19041+) or Windows 11 (64-bit)
- **Runtime:** Python 3.10+ *(not required if running the compiled PyInstaller executable)*

### Installation & Launch
```powershell
# 1. Clone the repository
git clone https://github.com/FL4K1/File_locator.git
cd File_locator

# 2. Create and activate a virtual environment (recommended)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Launch the desktop application
python -m app.main
```

### Run Verification & Benchmarks
```powershell
# Run the complete automated test suite (52 tests)
python -m pytest -v

# Run the 14-step End-to-End integration verification
python scripts/verify_e2e.py

# Run all suites sequentially (pytest + E2E + clean-machine packaging)
.\cmds_to_test\run_all_tests.ps1

# Run the 100,000-file scale benchmark
python scripts/run_benchmarks.py --count 100000 --batch 1000
```

### Build Standalone Windows Executable
```powershell
# Package a self-contained Windows bundle (PyInstaller onedir, excludes unused QtWebEngine/3D/QML)
python scripts/build_executable.py

# Output: dist\InvoiceLocator\InvoiceLocator.exe
# Verify on a sanitized environment (no Python on PATH):
python scripts/verify_clean_packaging.py
```

### Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + F` | Switch to Search view and focus input box |
| `Enter` | Execute instant search / reveal highlighted invoice in Windows Explorer |
| `Ctrl + C` | Copy full absolute path of selected invoice |
| `Esc` | Clear active search query |

---

## 7. Repository Structure

```text
File_locator/
├── .github/workflows/ci.yml        # Automated Windows CI (Python 3.11 & 3.13 pytest + E2E)
├── app/
│   ├── main.py                     # App composition root, Win32 single-instance mutex, CLI verify flags
│   ├── config/settings.py          # Persistent JSON settings under %LOCALAPPDATA%\InvoiceLocator
│   ├── domain/                     # Pure dataclasses, enums, repository interfaces & exceptions
│   ├── application/                # Search, Indexing, Extraction, Sync, Root & Maintenance services
│   ├── infrastructure/
│   │   ├── database/               # SQLite WAL manager, dedicated DBWriterThread, Schema v2 repositories
│   │   ├── excel/                  # openpyxl manifest parser (aliases) & styled audit workbook writer
│   │   ├── filesystem/             # Iterative scandir scanner, Win32 GetLongPathNameW, Watchdog WinAPI hook
│   │   ├── synchronization/        # Sliding-window EventDebouncer & incremental/startup reconcilers
│   │   └── logging/                # Rotating logger (5 MB, sanitized)
│   ├── workers/                    # PySide6 QThread workers for non-blocking indexing & batch extraction
│   └── ui/                         # Dark-themed Qt6 MainWindow, 5 views & interactive ResultsTable
├── scripts/                        # Benchmarking, synthetic generator, E2E, clean-machine & PyInstaller scripts
├── tests/                          # 52 tests across database, extraction, filesystem, sync, unit, windows & perf
├── cmds_to_test/                   # Terminal verification guide & PowerShell runner
├── docs/                           # Architecture, ADRs, security audit, release checklist & Proof of Work
└── LICENSE                         # MIT License
```

---

## 8. Documentation Index

| Document | Focus |
| :--- | :--- |
| **[Verification Report (Proof of Work)](docs/proof_of_work/VERIFICATION_REPORT.md)** | Live outputs for 52/52 tests, 14/14 E2E checks, clean-machine `.exe` gate, 100K benchmarks, `EXPLAIN QUERY PLAN`, and batch extraction |
| **[System Architecture](docs/ARCHITECTURE.md)** | Tiered design, concurrency & thread ownership, race-condition request IDs |
| **[Database Design](docs/DATABASE_DESIGN.md)** | SQLite WAL PRAGMAs, Schema v2 DDL, B-Tree indexes, FTS5 trigram fallback |
| **[Architecture Decisions (ADRs)](docs/DECISIONS.md)** | ADR-001 through ADR-009 documenting engineering trade-offs |
| **[Production Readiness Audit](docs/PRODUCTION_READINESS_AUDIT.md)** | Release gate audit across 5 adversarial Windows & concurrency scenarios |
| **[Empirical Benchmark Report](docs/PERFORMANCE_RESULTS.md)** | Schema v1 vs v2 scaling analysis and batch-size throughput matrix |
| **[Security & Privacy Spec](docs/SECURITY.md)** | Local-first threat model, parameterized SQL, zero shell injection |
| **[Deployment & Packaging Guide](docs/DEPLOYMENT.md)** | PyInstaller bundling, `%LOCALAPPDATA%` layout, Intune/SCCM silent rollout |
| **[Known Issues & Boundaries](docs/KNOWN_ISSUES.md)** | SMBv1 NAS limitations, WinError 1022 handling, substring scan bounds |
| **[Release Checklist](docs/RELEASE_CHECKLIST.md)** | Controlled pilot sign-off criteria |
| **[Terminal Testing Guide](cmds_to_test/TEST_COMMANDS.md)** | Step-by-step PowerShell verification workflows |

---

<div align="center">
<sub>Built with Python, PySide6 (Qt6), SQLite WAL, OpenPyXL & Watchdog • Designed for local-first reliability on Windows 10 & 11</sub>
</div>
