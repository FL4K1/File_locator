# Technical Specification: Invoice Locator

## 1. System Requirements
- **Operating System**: Windows 10, Windows 11 (64-bit).
- **Runtime Environment**: Python 3.10+ (or packaged native Windows EXE via PyInstaller).
- **Core Dependencies**:
  - `PySide6` (GUI framework)
  - `watchdog` (Filesystem event monitoring)
  - `sqlite3` (Bundled with Python standard library)
  - `pytest` (Test harness)

## 2. Supported Extensions & Normalization Rules
### Supported Extensions
- `.pdf` (Portable Document Format)
- `.xls` (Microsoft Excel 97-2003)
- `.xlsx` (Microsoft Excel OpenXML)
- `.xlsm` (Microsoft Excel Macro-Enabled)

Extensions are checked case-insensitively using lower-case comparison (`ext.lower() in {'.pdf', '.xls', '.xlsx', '.xlsm'}`).

### Filename Normalization
Normalization is deterministic:
1. Canonical Unicode normalization (NFC).
2. Whitespace trimming: remove leading and trailing spaces.
3. Lowercase conversion for index matching: `normalized_filename = filename.strip().lower()`.
4. Stem extraction: `normalized_stem = Path(filename).stem.strip().lower()`.
5. Punctuation preservation: Characters such as `-`, `_`, `.`, `#` are strictly preserved to maintain exact invoice numbering conventions (e.g. `INV-2026-001` vs `INV_2026_001`).

## 3. Directory Traversal Engine
- **Algorithm**: Iterative DFS with bounded deque stack.
- **Enumeration API**: `os.scandir(current_dir)`.
- **Link Handling**: `entry.is_symlink()` and reparse points are filtered out by default to eliminate junction and circular link traps.
- **Hidden Items**: Configurable exclusion (default ignores hidden directories starting with `.` or Windows hidden attribute).
- **Error Resilience**: `PermissionError` and `FileNotFoundError` (for transient files removed mid-scan) are caught per directory, recorded in the active `scan_runs` record, and traversal proceeds to sibling directories without terminating.

## 4. Search Ranking Algorithm
Search queries execute against SQLite indexes with ranked categories:
- **Rank 1**: Exact full filename match (e.g. `INV-2026-001.pdf`).
- **Rank 2**: Exact stem / invoice number match (e.g. `INV-2026-001` matching `INV-2026-001.pdf` and `INV-2026-001.xlsx`).
- **Rank 3**: Prefix match (e.g. `INV-2026` matching `INV-2026-001.pdf`).
- **Rank 4**: Substring / Contains match (e.g. `2026-001` matching `INV-2026-001.pdf`).

All duplicates are preserved and displayed with their respective root, relative path, and availability status.
