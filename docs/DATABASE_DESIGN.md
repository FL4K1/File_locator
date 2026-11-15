# Database Design: Invoice Locator

## Storage Location
All persistent data is stored outside the indexed invoice directories in the user's local application data folder:
`%LOCALAPPDATA%\InvoiceLocator\database\invoice_index.db`

In non-Windows environments (or during automated unit tests), it defaults to a configurable directory or temporary isolated path.

## PRAGMA Configuration
```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
PRAGMA cache_size = -64000; -- 64MB cache
PRAGMA temp_store = MEMORY;
```

## Schema Definitions

### 1. `roots`
Stores configured parent directories.
```sql
CREATE TABLE IF NOT EXISTS roots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    absolute_path TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    filesystem_type TEXT DEFAULT 'NTFS',
    volume_identity TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    last_successful_scan TEXT,
    synchronization_status TEXT DEFAULT 'IDLE'
);
```

### 2. `files`
Stores indexed file metadata.
```sql
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    root_id INTEGER NOT NULL REFERENCES roots(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    normalized_filename TEXT NOT NULL,
    normalized_stem TEXT NOT NULL,
    extension TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    file_size INTEGER NOT NULL DEFAULT 0,
    modified_at_ns INTEGER NOT NULL DEFAULT 0,
    volume_id TEXT,
    file_id TEXT,
    last_seen_scan_id INTEGER,
    status TEXT NOT NULL DEFAULT 'AVAILABLE', -- AVAILABLE, MISSING, DELETED, UNVERIFIED
    indexed_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CONSTRAINT uq_root_relpath UNIQUE (root_id, relative_path)
);

-- Crucial search and reconciliation indexes
CREATE INDEX IF NOT EXISTS idx_files_stem ON files(normalized_stem COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_files_filename ON files(normalized_filename COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_files_root_status ON files(root_id, status);
CREATE INDEX IF NOT EXISTS idx_files_root_scan ON files(root_id, last_seen_scan_id);
CREATE INDEX IF NOT EXISTS idx_files_extension ON files(extension);
```

### 3. `scan_runs`
Tracks historical scans and guarantees data integrity during partial interruptions.
```sql
CREATE TABLE IF NOT EXISTS scan_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    root_id INTEGER NOT NULL REFERENCES roots(id) ON DELETE CASCADE,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL DEFAULT 'RUNNING', -- RUNNING, COMPLETED, INTERRUPTED, FAILED
    files_discovered INTEGER NOT NULL DEFAULT 0,
    files_inserted INTEGER NOT NULL DEFAULT 0,
    files_updated INTEGER NOT NULL DEFAULT 0,
    files_removed INTEGER NOT NULL DEFAULT 0,
    skipped_directories INTEGER NOT NULL DEFAULT 0,
    errors_count INTEGER NOT NULL DEFAULT 0,
    scan_duration_ms INTEGER DEFAULT 0
);
```

### 4. `index_metadata`
Stores database version, checkpoints, and application state.
```sql
CREATE TABLE IF NOT EXISTS index_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
```

### 5. `files_fts` (Optional Virtual Table)
If SQLite includes FTS5 with trigram tokenizer:
```sql
CREATE VIRTUAL TABLE IF NOT EXISTS files_fts USING fts5(
    filename,
    normalized_stem,
    content='files',
    content_rowid='id',
    tokenize='trigram'
);
```
If unavailable, substring matching falls back to parameterized queries over `normalized_filename` and `normalized_stem` using standard B-tree prefix indexes and filtered containment.
