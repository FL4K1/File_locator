# Invoice Locator: Known Issues, Filesystem Boundaries & Operating Notes

## 1. Network Share & SMB Protocol Boundaries

### 1.1 Remote SMB Change Notification Latency
* **Observed Boundary:** When monitoring invoices hosted on remote network shares (`\\server\share\invoices` or mapped drive letters `Z:\...`), live change events depend strictly on the remote SMB server's change notification support.
* **Limitations:**
  - Older NAS firmware (e.g., Samba 3.x / legacy SMBv1) does not reliably dispatch recursive `ReadDirectoryChangesW` packets to Windows clients.
  - High network latency or temporary VPN disconnections can cause notification packet drops.
* **Mitigation:**
  - Invoice Locator includes automated Watchdog health checking (`check_watches_health`). If a watch fails or disconnects, the root transitions to `SyncStatus.NEEDS_RECONCILIATION`.
  - On application startup or network reconnection, background startup reconciliation synchronizes all offline changes without requiring user intervention.
  - Users can manually trigger a full re-scan at any time via the Root Management UI.

---

## 2. Windows Notification Buffer Overflow (WinError 1022)

* **Observed Boundary:** When massive filesystem event bursts occur (e.g. unzipping an archive with 10,000 invoices into a monitored directory), the Windows kernel notification buffer can fill up and drop events, returning `ERROR_NOTIFY_ENUM_DIR` (WinError 1022).
* **Mitigation & Recovery:**
  - The Watchdog WinAPI reader is hardened in `app/infrastructure/filesystem/watcher.py` to trap error 1022.
  - The root is immediately transitioned to `SyncStatus.NEEDS_RECONCILIATION`, and `SynchronizationService` launches an automatic full reconciliation scan to recover all unrecorded additions, moves, or deletions.
  - The reader thread does not crash, maintaining observation for subsequent changes.

---

## 3. Query Execution & Substring Fallback Profile

* **Exact & Prefix Lookups:** Fully indexed with `O(log N)` complexity via SQLite `MULTI-INDEX OR` B-Tree lookups. Responds in 0.50 ms – 23 ms across 100,000 records.
* **Substring Fallback:** Queries searching arbitrary mid-word patterns (e.g., `%88001%`) cannot utilize standard B-Tree range indexes and execute a filtered table scan.
* **Mitigation:** The search service bounds substring queries with a 200ms input debounce and a default query limit of 500 records to prevent UI stalls.

---

## 4. Windows Single-Instance Mutex & Window Activation

* **Behavior:** By default, Invoice Locator acquires a Windows named mutex (`Local\InvoiceLocator_SingleInstance_Mutex`).
* **Operational Note:** Launching a second application shortcut while an instance is already running brings the existing window to the foreground via `ShowWindow(SW_RESTORE)` and `SetForegroundWindow()`, exiting the second process cleanly.
* **Testing Override:** Multi-process test suites and headless automation use the `--allow-multiple-instances` CLI flag to bypass the single-instance gate.

---

## 5. Development & Test Environment Warnings

* **Python 3.14 LangSmith Warning:** Running pytest on Python 3.14 emits `DeprecationWarning: 'asyncio.iscoroutinefunction' is deprecated` from the third-party `langsmith` test harness. This warning is confined to testing environments and has zero impact on compiled production executables.
