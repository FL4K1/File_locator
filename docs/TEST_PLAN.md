# Test Plan & Verification Matrix: Invoice Locator

## 1. Test Strategy Overview
The testing framework uses `pytest` and spans unit, integration, filesystem, database, synchronization, and performance testing tiers:
- **Unit Tests**: Domain logic, normalization, extension detection, ranking heuristics, query parsing, path validation, adversarial string queries.
- **Filesystem Tests**: Deeply nested trees (up to 20 levels), Unicode folder/file names, permission denied directories, empty folders, symlinks, uppercase extensions (`.PDF`, `.XLSX`), directory moves.
- **Database Tests**: Schema initialization, migration runner, WAL concurrency, dedicated writer isolation, foreign key cascading, duplicate path rejection, backup API.
- **Synchronization Tests**: Watchdog file creation, deletion, rename, directory move, debouncing, queue overflow, and cold-restart reconciliation.
- **Performance Benchmarks**: Dedicated benchmarks measuring 10k, 50k, and 100k synthetic file records: measuring scanning throughput, batch insertion rate, database size, and P50/P95 search latency.
- **End-to-End Verification**: Complete 14-step automated verification covering live synchronization, duplicate ranking, explorer reveal, clipboard copying, and cold-start state persistence.

---

## 2. Test Execution & Coverage Summary

### Test Suite Execution:
```powershell
python -m pytest -v
```
**Results:** `31 passed in 4.63s`

### Complete Test Inventory:

| Test File | Test Case | Target Capability |
| :--- | :--- | :--- |
| `tests/database/test_connection.py` | `test_database_initialization_and_wal` | WAL mode, busy timeout, foreign keys enabled |
| `tests/database/test_connection.py` | `test_database_integrity_check` | PRAGMA integrity_check validation |
| `tests/database/test_connection.py` | `test_writer_thread_execution` | Single-writer FIFO transaction queue |
| `tests/database/test_connection.py` | `test_concurrent_readers_during_writer` | Concurrent read queries while writes stream |
| `tests/database/test_repositories.py` | `test_root_repository_crud` | Root creation, retrieval, updates, and deletion |
| `tests/database/test_repositories.py` | `test_file_repository_unique_constraint` | Composite uniqueness on (root_id, relative_path) |
| `tests/database/test_repositories.py` | `test_scan_run_lifecycle` | Scan run lifecycle metrics and status tracking |
| `tests/filesystem/test_movement_and_identity.py` | `test_directory_move_updates_nested_files` | Directory rename updates all child file paths in SQLite |
| `tests/filesystem/test_movement_and_identity.py` | `test_directory_deletion_removes_nested_files` | Directory deletion cascades removal to child records |
| `tests/filesystem/test_scanner.py` | `test_directory_scanner_nested_hierarchy` | Recursion depth traversal without stack overflow |
| `tests/filesystem/test_scanner.py` | `test_directory_scanner_unicode_and_special_chars` | Special symbols, non-ASCII Unicode, spaces in paths |
| `tests/filesystem/test_scanner.py` | `test_directory_scanner_cancellation` | Responsive thread cancellation mid-scan |
| `tests/performance/test_benchmarks.py` | `test_indexing_and_search_latency_target` | Ingestion < 2.0s and search latency < 30ms for 5,000 files |
| `tests/synchronization/test_debouncer.py` | `test_debouncer_coalesces_rapid_events` | Rapid write bursts collapsed into single event |
| `tests/synchronization/test_debouncer.py` | `test_debouncer_cancels_create_then_delete` | Ephemeral temp files purged from sync stream |
| `tests/synchronization/test_reconciliation.py` | `test_incremental_reconciliation_create_and_delete` | Incremental single-file creation and removal |
| `tests/synchronization/test_reconciliation.py` | `test_interrupted_scan_preserves_existing_records` | Aborted scans never purge unvisited files |
| `tests/synchronization/test_startup_reconciliation.py`| `test_overnight_changes_startup_reconciliation` | Reconciles files added/deleted while app was offline |
| `tests/unit/test_adversarial_queries.py` | `test_empty_and_whitespace_and_long_queries` | Query parser robustness against malformed input |
| `tests/unit/test_adversarial_queries.py` | `test_identical_invoice_in_five_folders` | Preserves and displays identical invoices in distinct paths |
| `tests/unit/test_adversarial_queries.py` | `test_substring_containment_disambiguation` | Substring query does not overshadow exact stem match |
| `tests/unit/test_adversarial_queries.py` | `test_search_with_and_without_extension` | Querying with `.pdf` or without matches target invoice |
| `tests/unit/test_normalization.py` | `test_normalize_filename_and_stem_standard` | NFC normalization, lowercase stem extraction |
| `tests/unit/test_normalization.py` | `test_normalize_filename_mixed_case_and_whitespace` | Trimming whitespace, mixed uppercase extensions |
| `tests/unit/test_normalization.py` | `test_normalize_preserves_special_punctuation` | Preserves hyphens, underscores, dots in stem |
| `tests/unit/test_normalization.py` | `test_supported_extensions` | Rejects non-invoice extensions, accepts supported set |
| `tests/unit/test_query_parser.py` | `test_search_query_initialization` | Search query tokenization |
| `tests/unit/test_query_parser.py` | `test_search_query_with_extension_filter` | Extension filtering flag extraction |
| `tests/unit/test_ranking.py` | `test_ranking_priority` | Exact stem > Prefix > Substring order |
| `tests/windows/test_file_access.py` | `test_file_exists_check` | Windows filesystem file availability check |
| `tests/windows/test_file_access.py` | `test_copy_text_normalization` | Canonical backslash normalization for clipboard |

---

## 3. End-to-End Automated Verification Script
Run `python scripts/verify_e2e.py` to execute all 14 end-to-end integration assertions against a dynamic filesystem workspace:
1. Synthetic hierarchy creation
2. Multi-extension invoice generation
3. Root registration and initial indexing
4. Index count verification in SQLite
5. Exact invoice number retrieval
6. Duplicate invoice retrieval across different directories
7. Absolute path validation
8. Clipboard string normalization
9. Windows Explorer reveal verification
10. Live background file creation tracking
11. Live search verification of newly created file
12. Live deletion tracking and automatic index purging
13. Application restart simulation
14. Immediate cold-start search retrieval without re-indexing
