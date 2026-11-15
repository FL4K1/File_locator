# Invoice Locator: Known Issues & Architectural Boundaries

## 1. Filesystem Boundaries & Platform Specifics

### 1.1 Network Shares & Non-NTFS Volumes (SMB / FAT32)
* **Observed Behavior:** Watchdog events on network shares (e.g. `\\server\invoices`) rely on the remote SMB server's change notification implementation. If network latency spikes or the server limits notification handles, change events may be delayed or dropped.
* **Mitigation / Fallback:** Invoice Locator includes a Watchdog health monitor with automatic fallback. If a watch fails or disconnects, the root directory transitions to `SyncStatus.NEEDS_RECONCILIATION`. Users can also trigger a manual re-scan at any time via the Root Management UI.

### 1.2 Windows Long Path Limitations in External Applications
* **Observed Behavior:** Invoice Locator transparently handles Windows paths exceeding 260 characters by applying canonical `\\?\` extended-length prefixes.
* **Limitation:** When clicking "Open File in Associated Application", the external third-party software (such as older PDF viewers or legacy versions of Microsoft Excel) may fail to open files if the third-party software lacks Windows long-path manifest support.
* **Mitigation:** The complete absolute path can always be copied to the clipboard via the "Copy Path" button or revealed in Windows Explorer.

### 1.3 NTFS Reparse Points and Directory Loops
* **Observed Behavior:** Symlinks and junction points linking back to ancestor directories can cause infinite recursion loops in naïve directory traversals.
* **Mitigation:** The recursive scanner in `app/infrastructure/filesystem/scanner.py` tracks canonical directory device and inode/identifier tuples to detect and skip cyclic reparse points.

---

## 2. User Interface & Display Boundaries

### 2.1 PySide6 Table Result Pagination & Rendering Limits
* **Observed Behavior:** Querying single-letter terms (e.g., "A" or "I") across a 250,000-file database returns tens of thousands of records. Rendering 50,000 table rows simultaneously in a standard QTableWidget can consume significant UI memory and introduce frame drops.
* **Mitigation:** The search service applies a default safety limit of 500 records per search query. The UI informs the user when search results are truncated, encouraging more specific queries.

### 2.2 Case Sensitivity Across Non-Windows Volumes
* **Observed Behavior:** Windows filesystems (NTFS, ReFS, FAT32) are case-insensitive by default. If invoice directories are hosted on a Linux NFS mount with case-sensitive filenames (e.g., `inv-001.pdf` and `INV-001.PDF` in the same directory), Invoice Locator normalizes both using case-insensitive stem matching.
* **Mitigation:** Unique composite keys in SQLite (`root_id`, `relative_path`) preserve distinct paths while search ranking indexes match both records.

---

## 3. Development & Environment Notes

### 3.1 Third-Party Library Warnings on Python 3.14
* **Observed Warning:** Running pytest under Python 3.14 produces `DeprecationWarning: 'asyncio.iscoroutinefunction' is deprecated` originating from the third-party `langsmith` telemetry package.
* **Status:** This warning is confined to external package imports in test environments and has zero impact on application runtime or compiled executable performance.
