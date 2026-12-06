# Proof of Work & Verification Report — Invoice Locator

> **Verification Timestamp:** `2026-12-06 13:15 +05:30`  
> **Host Environment:** Windows 11 (Build `10.0.26300`, 64-bit AMD64), 28 Logical Cores, 15.71 GB RAM, Local NVMe SSD (`NTFS`), Python `3.14.7`  
> **Repository Status:** All automated tests, end-to-end assertions, clean-machine standalone `.exe` checks, batch Excel extraction, SQLite query plans, and 100,000-file scale benchmarks executed and verified directly against the current codebase.

---

## Executive Verification Scorecard

| Verification Suite | Scope | Command | Result |
| :--- | :--- | :--- | :--- |
| **Unit, DB, Filesystem, Win32 & Sync Regression** | 7 test suites (database, extraction, filesystem, performance, synchronization, unit, windows) | `python -m pytest -v` | **52 / 52 PASSED** (`19.65s`) |
| **End-to-End Integration Suite** | Live Watchdog sync, duplicate detection, Explorer reveal, cold restart persistence | `python scripts/verify_e2e.py` | **14 / 14 STEPS PASSED** |
| **Clean-Machine Frozen `.exe` & Upgrade Gate** | Python removed from `PATH`, `PYTHONPATH`/`PYTHONHOME` cleared, cold DB init + in-place upgrade | `python scripts/verify_clean_packaging.py` | **9 / 9 STEPS PASSED** |
| **100,000-File Scale Benchmark** | Full traversal, SQLite WAL Schema v2 ingestion, P50/P95/P99 latencies, cold reconciliation | `python scripts/run_benchmarks.py --count 100000 --batch 1000` | **PASS** (`0.52 ms` P50 exact search) |
| **SQLite Query Optimizer Verification** | `EXPLAIN QUERY PLAN` on Exact & Prefix queries | In-process verification against Schema v2 | **0 Full-Table Scans** (`MULTI-INDEX OR`) |
| **Batch Excel Manifest Extraction** | Manifest parsing (aliases), conflict resolution, file copy, multi-sheet styled Excel audit report | `ExtractionService.execute_extraction()` | **PASS** (`5/5` manifest rows audited in `0.03s`) |

---

## 1. Automated Test Suite (`52 / 52 PASSED`)

Executed via `python -m pytest -v` (output paths normalized for portability):

```text
============================= test session starts =============================
platform win32 -- Python 3.14.7, pytest-9.2.0, pluggy-1.7.0
rootdir: <PROJECT_ROOT>
configfile: pyproject.toml
testpaths: tests
collected 52 items

tests/database/test_connection.py::test_database_initialization_and_wal PASSED [  1%]
tests/database/test_connection.py::test_database_integrity_check PASSED  [  3%]
tests/database/test_connection.py::test_writer_thread_execution PASSED   [  5%]
tests/database/test_connection.py::test_concurrent_readers_during_writer PASSED [  7%]
tests/database/test_multiprocess_safety.py::test_single_instance_mutex_detection PASSED [  9%]
tests/database/test_multiprocess_safety.py::test_concurrent_multiprocess_database_access PASSED [ 11%]
tests/database/test_repositories.py::test_root_repository_crud PASSED    [ 13%]
tests/database/test_repositories.py::test_file_repository_unique_constraint PASSED [ 15%]
tests/database/test_repositories.py::test_scan_run_lifecycle PASSED      [ 17%]
tests/extraction/test_excel_parser.py::test_excel_parser_standard_headers PASSED [ 19%]
tests/extraction/test_excel_parser.py::test_excel_parser_column_aliases PASSED [ 21%]
tests/extraction/test_excel_parser.py::test_excel_parser_missing_invoice_name_column PASSED [ 23%]
tests/extraction/test_extraction_service.py::test_extraction_service_full_pipeline PASSED [ 25%]
tests/extraction/test_file_copier.py::test_file_copier_standard_copy PASSED [ 26%]
tests/extraction/test_file_copier.py::test_file_copier_conflict_rename PASSED [ 28%]
tests/extraction/test_file_copier.py::test_file_copier_conflict_skip PASSED [ 30%]
tests/extraction/test_file_copier.py::test_file_copier_conflict_overwrite PASSED [ 32%]
tests/extraction/test_file_copier.py::test_file_copier_nonexistent_source PASSED [ 34%]
tests/filesystem/test_movement_and_identity.py::test_directory_move_updates_nested_files PASSED [ 36%]
tests/filesystem/test_movement_and_identity.py::test_directory_deletion_removes_nested_files PASSED [ 38%]
tests/filesystem/test_scanner.py::test_directory_scanner_nested_hierarchy PASSED [ 40%]
tests/filesystem/test_scanner.py::test_directory_scanner_unicode_and_special_chars PASSED [ 42%]
tests/filesystem/test_scanner.py::test_directory_scanner_cancellation PASSED [ 44%]
tests/performance/test_benchmarks.py::test_indexing_and_search_latency_target PASSED [ 46%]
tests/synchronization/test_concurrent_reconciliation.py::test_concurrent_filesystem_changes_during_reconciliation PASSED [ 48%]
tests/synchronization/test_debouncer.py::test_debouncer_coalesces_rapid_events PASSED [ 50%]
tests/synchronization/test_debouncer.py::test_debouncer_cancels_create_then_delete PASSED [ 51%]
tests/synchronization/test_reconciliation.py::test_incremental_reconciliation_create_and_delete PASSED [ 53%]
tests/synchronization/test_reconciliation.py::test_interrupted_scan_preserves_existing_records PASSED [ 55%]
tests/synchronization/test_startup_reconciliation.py::test_overnight_changes_startup_reconciliation PASSED [ 57%]
tests/unit/test_adversarial_queries.py::test_empty_and_whitespace_and_long_queries PASSED [ 59%]
tests/unit/test_adversarial_queries.py::test_identical_invoice_in_five_folders PASSED [ 61%]
tests/unit/test_adversarial_queries.py::test_substring_containment_disambiguation PASSED [ 63%]
tests/unit/test_adversarial_queries.py::test_search_with_and_without_extension PASSED [ 65%]
tests/unit/test_indexing_worker_lifecycle.py::test_indexing_worker_signals_and_thread_safety PASSED [ 67%]
tests/unit/test_indexing_worker_lifecycle.py::test_roots_view_active_worker_tracking PASSED [ 69%]
tests/unit/test_normalization.py::test_normalize_filename_and_stem_standard PASSED [ 71%]
tests/unit/test_normalization.py::test_normalize_filename_mixed_case_and_whitespace PASSED [ 73%]
tests/unit/test_normalization.py::test_normalize_preserves_special_punctuation PASSED [ 75%]
tests/unit/test_normalization.py::test_supported_extensions PASSED       [ 76%]
tests/unit/test_query_parser.py::test_search_query_initialization PASSED [ 78%]
tests/unit/test_query_parser.py::test_search_query_with_extension_filter PASSED [ 80%]
tests/unit/test_ranking.py::test_ranking_priority PASSED                 [ 82%]
tests/unit/test_search_resilience.py::test_token_and_typo_resilient_search PASSED [ 84%]
tests/windows/test_buffer_overflow.py::test_windows_notification_buffer_overflow_recovery PASSED [ 86%]
tests/windows/test_buffer_overflow.py::test_watcher_health_check_detects_stopped_watch PASSED [ 88%]
tests/windows/test_file_access.py::test_file_exists_check PASSED         [ 90%]
tests/windows/test_file_access.py::test_copy_text_normalization PASSED   [ 92%]
tests/windows/test_path_canonicalization.py::test_real_short_and_long_83_paths PASSED [ 94%]
tests/windows/test_path_canonicalization.py::test_nonexistent_and_deleted_paths_canonicalization PASSED [ 96%]
tests/windows/test_path_canonicalization.py::test_sibling_directory_confusion_prevention PASSED [ 98%]
tests/windows/test_path_canonicalization.py::test_relative_path_no_short_name_leakage PASSED [100%]

====================== 52 passed, 13 warnings in 19.65s =======================
```

---

## 2. 14-Step End-to-End Integration Suite

Executed via `python scripts/verify_e2e.py`:

```text
======================================================================
INVOICE LOCATOR: END-TO-END VERIFICATION SUITE
======================================================================

[Step 1 & 2] Generating test invoices in directory tree...
[Step 3] Registering root directory and starting initial indexing...
  Scan Run Status: COMPLETED, Files Discovered: 4
[Step 4] Total indexed records in database: 4
[Step 5] Searching exact invoice number 'INV-2026-88001'...
  Found 2 matches. Top match rank: EXACT_STEM, filename: INV-2026-88001.pdf
[Step 6] Searching duplicate invoice 'INV-2026-99000'...
  Found 2 duplicates:
    - [PDF] INV-2026-99000.pdf at 2026\Q1\INV-2026-99000.pdf
    - [XLSX] INV-2026-99000.xlsx at 2026\Q2\INV-2026-99000.xlsx
[Step 7] Verifying absolute paths...
  Verified path: <TEMP>\e2e_workspace\2026\Q1\INV-2026-99000.pdf
  Verified path: <TEMP>\e2e_workspace\2026\Q2\INV-2026-99000.xlsx
[Step 8] Testing copy path...
  Clipboard string: <TEMP>\e2e_workspace\2026\Q1\INV-2026-88001.pdf
[Step 9] Testing reveal in Explorer validation...
[Step 10 & 11] Adding new invoice while live sync is running...
  Live sync search result count: 1
  Live synchronization verified: File automatically indexed!
[Step 12] Testing live deletion synchronization...
  Search count after file deletion is 0: True
  Deletion synchronization verified: File automatically removed from index!
[Step 13 & 14] Testing application restart and index persistence...
  Persisted files count on fresh restart: 4
  Immediate search on restart verified without re-indexing!

======================================================================
ALL 14 END-TO-END VERIFICATION STEPS PASSED SUCCESSFULLY!
======================================================================
```

---

## 3. Clean-Machine Packaging & In-Place Upgrade Validation

Executed via `python scripts/verify_clean_packaging.py` with Python, Anaconda, `PYTHONPATH`, and `PYTHONHOME` stripped from the child process environment:

```text
======================================================================
CLEAN-MACHINE PACKAGING & DEPLOYMENT VALIDATION SUITE
======================================================================

[Step 1] Measuring PyInstaller Distribution Payload:
  Distribution Location:     <PROJECT_ROOT>\dist\InvoiceLocator
  Total Distribution Files:  247
  Total Distribution Size:   166.09 MB
  Main Executable Stub Size: 7.09 MB

[Step 2] Setting up clean-machine isolated directory structure...
  Deploying distribution bundle to <TEMP>\clean_machine_env\ProgramFiles\InvoiceLocator...

[Step 3] Staging initial invoice documents on clean filesystem...
[Step 4] Sanitizing process environment (removing Python from PATH)...
[Step 5] Launching standalone executable in sanitized clean environment...
  Process Return Code: 0
  Process Output:
VERIFY_FROZEN: True
VERIFY_DB_PATH: <TEMP>\clean_machine_env\UserAppData\Local\InvoiceLocator\database\invoice_index.db
VERIFY_INDEXED_COUNT: 2
VERIFY_SEARCH_FOUND: 1

  Verified persisted database created at: <TEMP>\clean_machine_env\UserAppData\Local\InvoiceLocator\database\invoice_index.db (69632 bytes)

[Step 6] Adding new invoice while application is closed...
[Step 7] Simulating in-place application upgrade (re-deploying binaries)...
[Step 8] Re-launching upgraded application to verify persistence & upgrade safety...
  Process Return Code: 0
  Process Output:
VERIFY_FROZEN: True
VERIFY_DB_PATH: <TEMP>\clean_machine_env\UserAppData\Local\InvoiceLocator\database\invoice_index.db
VERIFY_INDEXED_COUNT: 3
VERIFY_SEARCH_FOUND: 1

[Step 9] Cleaning up simulation environment...

======================================================================
ALL CLEAN-MACHINE PACKAGING & UPGRADE VALIDATIONS PASSED!
======================================================================
```

---

## 4. 100,000-File Benchmark Run (Schema v2 — 8 B-Tree Indexes)

Executed via `python scripts/run_benchmarks.py --count 100000 --batch 1000`:

```text
============================================================
BENCHMARK RUN: 100,000 INVOICE FILES (Batch Size: 1000)
============================================================
OS: Windows 11 (Build 10.0.26300)
Python: 3.14.7
RAM: 15.71 GB, Cores: 28

[1/5] Using existing synthetic dataset at benchmark_data\dataset_100000...
[2/5] Initializing local SQLite database...
[3/5] Starting full recursive scan and batched indexing (100,000 files)...
Indexing Complete!
  Files Indexed:      100,000
  Duration:           38.65 s
  Throughput:         2587.4 files/sec
  Database Size:      51.81 MB
  WAL File Size:      9.20 MB
  Memory (RSS):       32.5 MB -> 93.3 MB (Delta: +60.8 MB)

[4/5] Benchmarking Search Latency (Exact, Prefix, Substring, Duplicates)...
  Exact Search (100 queries):
    P50: 0.52 ms | P95: 0.66 ms | P99: 15.22 ms | Min: 0.47 ms | Max: 15.22 ms
  Prefix Search (40 queries):
    P50: 9.29 ms | P95: 84.46 ms
  Duplicate Invoice Query ('INV-DUP-2026-00010'): Found 2 matching entries in different folders.

[5/5] Benchmarking Cold Startup Restoration & Reconciliation Time...
  Cold Database Restoration Time: 3.76 ms
  First Search on Cold Start: 9.75 ms (Found 1 records)
  Startup Reconciliation Scan: 35.74 s (100,000 verified)

Benchmark completed successfully.
```

---

## 5. SQLite `EXPLAIN QUERY PLAN` Verification

Verified directly against Schema v2 (`idx_files_filename`, `idx_files_stem`):

```text
-- EXACT_MATCH --
   {'id': 5, 'parent': 0, 'notused': 0, 'detail': 'MULTI-INDEX OR'}
   {'id': 6, 'parent': 5, 'notused': 0, 'detail': 'INDEX 1'}
   {'id': 14, 'parent': 6, 'notused': 61, 'detail': 'SEARCH f USING INDEX idx_files_filename (normalized_filename=?)'}
   {'id': 19, 'parent': 5, 'notused': 0, 'detail': 'INDEX 2'}
   {'id': 27, 'parent': 19, 'notused': 61, 'detail': 'SEARCH f USING INDEX idx_files_stem (normalized_stem=?)'}
   {'id': 37, 'parent': 0, 'notused': 45, 'detail': 'SEARCH r USING INTEGER PRIMARY KEY (rowid=?)'}

-- PREFIX_MATCH --
   {'id': 5, 'parent': 0, 'notused': 0, 'detail': 'MULTI-INDEX OR'}
   {'id': 6, 'parent': 5, 'notused': 0, 'detail': 'INDEX 1'}
   {'id': 14, 'parent': 6, 'notused': 61, 'detail': 'SEARCH f USING INDEX idx_files_filename (normalized_filename=?)'}
   {'id': 19, 'parent': 5, 'notused': 0, 'detail': 'INDEX 2'}
   {'id': 27, 'parent': 19, 'notused': 61, 'detail': 'SEARCH f USING INDEX idx_files_stem (normalized_stem=?)'}
   {'id': 32, 'parent': 5, 'notused': 0, 'detail': 'INDEX 3'}
   {'id': 44, 'parent': 32, 'notused': 163, 'detail': 'SEARCH f USING INDEX idx_files_stem (normalized_stem>? AND normalized_stem<?)'}
   {'id': 50, 'parent': 5, 'notused': 0, 'detail': 'INDEX 4'}
   {'id': 62, 'parent': 50, 'notused': 163, 'detail': 'SEARCH f USING INDEX idx_files_filename (normalized_filename>? AND normalized_filename<?)'}
   {'id': 79, 'parent': 0, 'notused': 45, 'detail': 'SEARCH r USING INTEGER PRIMARY KEY (rowid=?)'}
```

---

## 6. Batch Excel Manifest Extraction Pipeline Proof

Verified against a 5-row synthetic audit manifest (`250` indexed invoices, `ConflictStrategy.RENAME`):

```text
Total Rows:       5
Found & Copied:   3
Partial Matches:  1
Not Found:        1
Files Copied:     5
Elapsed (sec):    0.0291
Output Sheets:    ['Extraction Summary', 'Audit_Requests']
  Row: ('Invoice Name', 'File Type', 'Match Mode', 'Priority', 'Extraction Status', 'Files Copied', 'Copied Filenames', 'Copied File Types')
  Row: ('INV-2026-00421', 'PDF, XLSX', 'EXACT', 'all', '✅ Found & Copied', 2, 'INV-2026-00421.pdf; INV-2026-00421.xlsx', 'PDF; XLSX')
  Row: ('INV-2026-00422', 'PDF', 'EXACT', 'first', '✅ Found & Copied', 1, 'INV-2026-00422.pdf', 'PDF')
  Row: ('INV-2026-0042', 'Any', 'PREFIX', 'newest', '⚠️ Partial Match', 1, 'INV-2026-00421_DUP_BACKUP.pdf', 'PDF')
  Row: ('BILL-2026-99102', 'PDF', 'EXACT', 'first', '✅ Found & Copied', 1, 'BILL-2026-99102.pdf', 'PDF')
  Row: ('INV-2026-99999-MISSING', 'PDF', 'EXACT', 'first', '❌ Not Found', 0, '-', '-')
```
