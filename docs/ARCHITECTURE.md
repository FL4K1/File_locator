# System Architecture: Invoice Locator

## 1. Overview
**Invoice Locator** is an enterprise-grade, local-first Windows desktop application engineered to index and rapidly locate PDF and Excel invoice documents distributed across complex, deeply nested directory hierarchies containing 100,000+ files.

The core philosophy is:
> **Index once. Search instantly. Synchronize intelligently.**

---

## 2. Architectural Tiers

```
+-----------------------------------------------------------------------------------+
|                           Presentation Layer (PySide6)                            |
|  - MainWindow (Modern Dark/Light UI, Navigation, Global Shortcuts)               |
|  - SearchView (Instant Search Input, Type Filters, Match Highlighting)            |
|  - RootsView (Add/Remove Parent Folders, Reindex, Status Indicators)              |
|  - DashboardView (Telemetry, Scan Stats, Latency Metrics, Health Diagnostics)     |
|  - SettingsView (Exclusions, Batch Sizing, Debounce Windows, Logging)            |
+-----------------------------------------+-----------------------------------------+
                                          | Signals / Slots (Thread-safe)
+-----------------------------------------v-----------------------------------------+
|                               Background Workers                                  |
|  - IndexingWorker (Async Scanning & Progress Emission via QThread)                |
|  - SearchWorker (Debounced Asynchronous Query Execution with Request ID guards)  |
|  - StartupReconcileWorker (Background Startup Filesystem Verification)            |
|  - SynchronizationWorker (Watchdog Event Consumption & Sliding Window Debouncer)  |
+-----------------------------------------+-----------------------------------------+
                                          | In-process Service Calls
+-----------------------------------------v-----------------------------------------+
|                                Application Services                               |
|  - SearchService (Query Parsing, Multi-stem Ranking, B-Tree Query Optimizer)      |
|  - IndexingService (Iterative Traversal, Pipeline Dispatch, Stale Reconciliation) |
|  - SynchronizationService (Debouncing Watchdog Events, Checkpointing, Fallback)   |
|  - RootManagementService (Folder Validation, 8.3 Path Resolution, Volume Detect)  |
|  - FileAccessService (Safe Clipboard Copy, Windows Explorer Reveal, Launch)       |
|  - DatabaseMaintenanceService (Vacuum, Backup, Integrity Checks, WAL Checkpoint)  |
+-----------------------------------------+-----------------------------------------+
                                          |
        +---------------------------------+---------------------------------+
        |                                                                   |
+-------v----------------------------------+ +------------------------------v------+
|       Filesystem Infrastructure          | |              Persistence Layer               |
|  - Recursive Scanner (Iterative scandir) | |  - SQLite Database (WAL Mode)                |
|  - Metadata Extractor (stat_result)      | |  - Dedicated Single Writer Queue             |
|  - Watchdog Filesystem Watcher           | |  - Independent Reader Connections            |
|  - Windows Identity & Reparse Detector   | |  - B-Tree Exact & Stem Indexes (NOCASE)      |
|  - Path Normalizer (Unicode/8.3/Long)    | |  - FTS5 Trigram / Substring Fallback         |
+------------------------------------------+ +----------------------------------------------+
```

---

## 3. Concurrency & Thread Ownership
To guarantee that the UI never freezes and that SQLite never throws `sqlite3.OperationalError: database is locked`:
1. **UI Thread (Main Thread)**: Handles user interaction, input debouncing, rendering results tables, and listening to PySide6 signals. No disk I/O or database writes occur here.
2. **Dedicated Database Writer Thread (`DatabaseWriter`)**: A thread-safe bounded FIFO queue processes all database mutation commands (inserts, updates, status changes, deletions) serially on a dedicated SQLite connection.
3. **Independent Reader Connections**: Search workers execute SELECT queries on distinct, short-lived read connections with `PRAGMA query_only = ON`. SQLite WAL mode allows concurrent readers while writes are actively streaming.
4. **Directory Scanner Thread**: Iteratively enumerates directory entries using `os.scandir()`, buffers records in memory batches of configurable size (default 1,000–2,000), and transmits them to the Writer Queue.
5. **Watchdog Thread & Debouncer**: Monitors filesystem notifications in the background, debounces burst events per path (200–300ms window), and forwards normalized filesystem event records to the synchronization processor.
6. **Startup Reconciliation Worker**: Spawns asynchronously on cold application start, leaving previous database records accessible to search immediately, while conducting background reconciliation to transition stale records to verified.

---

## 4. Key Hardening Subsystems

### 4.1 Windows 8.3 Short-Path Alias Resolution
Windows filesystems often present short path aliases (e.g. `JOHNDO~1` for `John Doe`) in temporary folders, user profiles, or mapped drives. Invoice Locator enforces canonical resolution using `GetLongPathNameW` and `Path.resolve()` in `path_utils.normalize_path()` and `path_utils.get_relative_path()`, preventing lexical mismatch in Watchdog event reconciliation.

### 4.2 SQLite Schema v2 with B-Tree Collation
Columns `normalized_stem` and `normalized_filename` are declared with `COLLATE NOCASE`. The B-tree indexes `idx_files_stem` and `idx_files_filename` enable SQLite's `MULTI-INDEX OR` query optimizer. Exact stem searches achieve sub-millisecond lookups (P50: 0.50 ms) without full table scans.

### 4.3 Asynchronous Search Race Condition Guarding
In `SearchView`, every search trigger increments a monotonic `request_id`. `SearchWorker` threads emit their `request_id` alongside results. The UI discards results from stale request IDs, ensuring that fast typing never allows an older query to overwrite newer search results.
