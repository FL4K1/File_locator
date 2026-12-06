# Architecture & Engineering Decisions Record (ADR)

## ADR-001: Local-First Desktop Architecture with PySide6 & SQLite
- **Date**: 2026-11-15
- **Status**: Accepted
- **Context**: The user requires a high-performance Windows desktop application to index and locate invoices across 100,000+ files without sending any data to external servers or cloud services.
- **Decision**: Use PySide6 (Qt for Python) for the presentation layer and SQLite with Write-Ahead Logging (WAL) for local persistence. SQLite offers microsecond-level indexed lookups, zero server management, transaction durability, and seamless desktop deployment.
- **Consequences**: No external database service required. Memory overhead is strictly bounded. Search responds within single-digit milliseconds for indexed queries.

## ADR-002: Dedicated SQLite Single-Writer with Concurrent Read Connections
- **Date**: 2026-11-15
- **Status**: Accepted
- **Context**: In SQLite, concurrent writes from multiple threads cause `database is locked` (`sqlite3.OperationalError`). Search queries must never be blocked by background indexing or filesystem events.
- **Decision**: Implement a dedicated single-writer queue/worker pattern for all mutation operations (insert, update, delete, checkpoint) and independent, short-lived read-only connections for search queries with `PRAGMA query_only = ON` and `busy_timeout = 5000`. WAL mode (`PRAGMA journal_mode = WAL`) is enforced.
- **Consequences**: Search queries can execute concurrently without blocking or being blocked by long-running background indexing batches.

## ADR-003: High-Performance Iterative Filesystem Scanner using `os.scandir`
- **Date**: 2026-11-15
- **Status**: Accepted
- **Context**: Traversing deeply nested directories with 100,000+ files can exceed Python's recursion limit and cause heavy memory spikes if directory trees are loaded into lists.
- **Decision**: Use iterative traversal with an explicit deque stack and `os.scandir()`. `os.scandir()` returns `DirEntry` objects on Windows, retrieving file attributes (type, size, mtime) directly from directory enumerations without calling `os.stat()` repeatedly.
- **Consequences**: Deep directory hierarchies never hit stack overflow. Symbolic links and junctions are skipped by default (`follow_symlinks=False`) to avoid circular traversal. Memory consumption is limited to the current directory stack depth.

## ADR-004: Two-Tier Search Engine (B-Tree Exact/Prefix + Trigram / Substring Fallback)
- **Date**: 2026-11-15
- **Status**: Accepted
- **Context**: Invoices are searched by invoice number (e.g., `INV-2026-001`), filename (`INV-2026-001.pdf`), prefix (`INV-2026`), or partial substring (`2026-001`). Exact and prefix searches must execute in < 10ms.
- **Decision**: Index `normalized_stem` and `normalized_filename` using standard SQLite B-tree indexes (`COLLATE NOCASE`). For partial/substring search, detect if SQLite FTS5 with `trigram` tokenizer is compiled and available; if available, leverage FTS5 trigram virtual table; if unavailable, seamlessly fall back to indexed prefix matching and bounded parameterized `LIKE '%term%'` without crashing or failing.
- **Consequences**: Zero external dependency. Graceful degradation across various Windows Python SQLite builds. Sub-millisecond exact searches at 100k+ records.

## ADR-005: Safe Reconciliation and Scan-Run Integrity
- **Date**: 2026-11-15
- **Status**: Accepted
- **Context**: If an indexing scan is interrupted, cancelled, or encounters permission errors in certain directories, missing files must NOT be falsely marked as deleted.
- **Decision**: Introduce a `scan_runs` record with a unique `scan_id`. During indexing, visited records are tagged with `last_seen_scan_id = scan_id`. Full reconciliation (marking unvisited records as removed/missing) is ONLY executed if the scan run completed successfully with `errors_count == 0` and no aborted directories. If partial, unvisited records remain in status `UNKNOWN` or previous valid state, and an audit warning is generated.
- **Consequences**: Absolute data integrity. No false file loss during interrupted scans.

## ADR-006: Hybrid Synchronization (Watchdog Event Debouncing + Full Reconciliation)
- **Date**: 2026-11-15
- **Status**: Accepted
- **Context**: Real-time filesystem changes (new invoices saved from ERP/email) must update the index without requiring manual re-indexing. However, filesystem events arrive in bursts (e.g. temporary write, rename, metadata update).
- **Decision**: Use `watchdog` to monitor active roots. Feed events into a bounded queue with debouncing (coalescing events for the same path over 300ms). Never write to the database inside the watchdog callback. Implement startup reconciliation to detect changes that occurred while the application was closed.
- **Consequences**: Low CPU usage, no UI stuttering, accurate live synchronization.

## ADR-007: Safe Windows Explorer Integration & Path Handling
- **Date**: 2026-11-15
- **Status**: Accepted
- **Context**: Revealing a file in Windows Explorer or opening it with its default program must be immune to command injection and handle spaces, Unicode characters, and long paths.
- **Decision**: Use `subprocess.Popen` with argument lists (never `shell=True`) invoking `explorer.exe /select,"<path>"` for reveal, and `os.startfile(path)` for opening files after verifying path existence. Long path prefix `\\?\` is supported for paths exceeding 260 characters.
- **Consequences**: Secure, native Windows user experience with zero shell injection vulnerability.

## ADR-008: Canonical Resolution of Windows 8.3 Short-Path Aliases
- **Date**: 2026-11-15
- **Status**: Accepted
- **Context**: On Windows, temporary paths and user directories often contain 8.3 short names (e.g. `C:\Users\JOHNDO~1\...`). Pure string matching in Watchdog event debouncers failed to match long paths stored in the database.
- **Decision**: Enforce `Path(p).resolve()` across all root registrations and relative path computations in `path_utils.py` and `reconciliation.py`.
- **Consequences**: 100% reliable event matching across all Windows drive mounts and temporary directories.

## ADR-009: Monotonic Request Sequence IDs in Asynchronous Search UI
- **Date**: 2026-11-15
- **Status**: Accepted
- **Context**: Rapid typing in the search box triggered concurrent background worker threads. Slower, earlier queries occasionally resolved after faster, newer queries, displaying stale search results.
- **Decision**: Assign a strictly increasing integer `request_id` to each search query dispatched. The UI worker emits the `request_id` with its results. The UI drops any results where `request_id < latest_request_id`.
- **Consequences**: Elimination of search race conditions; guaranteed deterministic UI rendering.
