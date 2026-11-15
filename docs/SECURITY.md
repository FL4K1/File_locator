# Security & Privacy Specification: Invoice Locator

## 1. Local-First Security Architecture
Invoice Locator adheres to a strict zero-trust, local-only architecture designed for sensitive enterprise accounting environments:
- **Zero Cloud Communication**: No external network requests, outbound API calls, telemetry, or remote crash reporting.
- **No Document Parsing / Execution**: Files are never opened for reading, execution, or interpretation during scanning. No macro execution, no PDF script rendering, and no OCR execution.
- **Read-Only Invoices**: Original invoice repositories are strictly read-only from the application's perspective. The application never creates, modifies, moves, or deletes any user document in the monitored roots.

---

## 2. Process Execution & Shell Injection Prevention
- All OS-level interactions (such as opening Windows Explorer or launching the associated file viewer) use parameterized APIs (`subprocess.Popen(["explorer.exe", f"/select,{path}"])`) without `shell=True`.
- Filenames and paths containing spaces, double quotes, ampersands, or Unicode characters are safely handled without argument injection vulnerabilities.
- Executable files (`.exe`, `.bat`, `.cmd`, `.ps1`, `.vbs`) are rejected by the scanner whitelist; only `.pdf`, `.xls`, `.xlsx`, and `.xlsm` are registered.

---

## 3. SQL Injection & Path Traversal Prevention
- **Parameterized SQL Queries**: 100% of database interactions (selects, batch upserts, updates, status transitions) use parameterized query bindings (`?`). Zero dynamic SQL string concatenation exists in the data layer.
- **Path Traversal Protection**: Relative paths are validated and computed using `Path.resolve()`. Absolute paths are derived strictly by anchoring relative paths to the registered root's canonical directory path.

---

## 4. Data Protection at Rest
- The SQLite database, configuration files, and rolling log files are stored under `%LOCALAPPDATA%\InvoiceLocator\`, inheriting Windows user account access control lists (ACLs). Other non-administrative Windows user accounts cannot inspect the index or logs.
- Rotating log files are capped in size (max 5 MB, 3 backups) and sanitize query strings to avoid leaking sensitive invoice identifiers into unencrypted log files.
