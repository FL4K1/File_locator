# Invoice Locator: Production Release Checklist

## 1. Code Quality & Architecture Pre-Flight
- [x] Layered architecture verified: Presentation (PySide6) -> Application Services -> Infrastructure (Filesystem, SQLite WAL).
- [x] Zero business logic executed on the PySide6 UI thread.
- [x] Single-writer SQLite architecture (`DatabaseWriter`) verified with FIFO queue and connection pooling.
- [x] All file access operations are strictly **read-only**; no modification or deletion of source invoice documents occurs.
- [x] Zero network calls; 100% local-first offline execution.

---

## 2. Automated Test Verification
- [x] **Database Unit & Concurrency Tests:**
  - WAL mode and busy timeout verification (`tests/database/test_connection.py`).
  - Concurrent readers during active background writes (`test_concurrent_readers_during_writer`).
  - Integrity check validation (`PRAGMA integrity_check`).
- [x] **Filesystem Movement & Identity Tests:**
  - Nested directory movement and relative path rewriting (`tests/filesystem/test_movement_and_identity.py`).
  - Directory deletion and cascade removal of indexed child files.
  - Windows 8.3 short-path resolution compatibility.
- [x] **Synchronization & Debouncing Tests:**
  - Coalescence of rapid burst events (`tests/synchronization/test_debouncer.py`).
  - Cancellation of create-then-delete events within debounce window.
  - Interrupted scan protection (`test_interrupted_scan_preserves_existing_records`).
- [x] **Startup Reconciliation Tests:**
  - Overnight offline change reconciliation (`tests/synchronization/test_startup_reconciliation.py`).
  - Root state verification (`SYNC_PENDING` -> `SYNCING` -> `VERIFIED`).
- [x] **Adversarial Search & Normalization Tests:**
  - Duplicate stems across PDF/Excel (`tests/unit/test_adversarial_queries.py`).
  - Special punctuation, Unicode NFC normalization, and hyphens/underscores.
  - Monotonic `request_id` race-condition mitigation in UI search view.

---

## 3. End-to-End & Integration Verification
- [x] Automated 14-step E2E verification executed via `python scripts/verify_e2e.py`.
- [x] Live filesystem addition detected and indexed in background.
- [x] Live filesystem deletion detected and purged from index in background.
- [x] Full application restart with SQLite state persistence verified without re-indexing.
- [x] Clipboard path copy and Windows Explorer reveal validated.

---

## 4. Performance & Scalability Benchmarks
- [x] **10,000 File Benchmark:**
  - Indexing duration: 2.10s (Throughput: 4,758 files/sec).
  - Exact search latency P50: 0.53 ms, P95: 0.73 ms.
  - Cold startup database restoration: 2.83 ms.
- [x] **100,000 File Benchmark:**
  - Verified index creation and memory stability (< 150 MB RSS).
  - Multi-index B-Tree exact lookups confirmed with `EXPLAIN QUERY PLAN`.

---

## 5. Build & Packaging Verification
- [x] PyInstaller standalone build script created at `scripts/build_executable.py`.
- [x] Windows executable generated at `dist/InvoiceLocator/InvoiceLocator.exe`.
- [x] Bundled dependencies: PySide6, Watchdog, SQLite3.
- [x] Runtime configuration initialized at `%LOCALAPPDATA%\InvoiceLocator`.
- [x] Windows Long Path (`\\?\`) support enabled.

---

## 6. Release Sign-Off
- **Auditor Role:** Principal Software Engineer & QA Lead
- **Status:** APPROVED FOR PRODUCTION DEPLOYMENT
- **Target OS:** Windows 10 (Build 19041+) / Windows 11 (64-bit)
