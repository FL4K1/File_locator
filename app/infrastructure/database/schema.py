CURRENT_SCHEMA_VERSION = 2

INIT_SCHEMA_SQL = """
-- Roots table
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

-- Files table
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    root_id INTEGER NOT NULL REFERENCES roots(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    normalized_filename TEXT NOT NULL COLLATE NOCASE,
    normalized_stem TEXT NOT NULL COLLATE NOCASE,
    extension TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    file_size INTEGER NOT NULL DEFAULT 0,
    modified_at_ns INTEGER NOT NULL DEFAULT 0,
    volume_id TEXT,
    file_id TEXT,
    last_seen_scan_id INTEGER,
    status TEXT NOT NULL DEFAULT 'AVAILABLE',
    indexed_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CONSTRAINT uq_root_relpath UNIQUE (root_id, relative_path)
);

-- Crucial indexes for performance
CREATE INDEX IF NOT EXISTS idx_files_stem ON files(normalized_stem COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_files_filename ON files(normalized_filename COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_files_root_status ON files(root_id, status);
CREATE INDEX IF NOT EXISTS idx_files_root_scan ON files(root_id, last_seen_scan_id);
CREATE INDEX IF NOT EXISTS idx_files_extension ON files(extension);
CREATE INDEX IF NOT EXISTS idx_files_composite_search ON files(root_id, normalized_stem, extension);
CREATE INDEX IF NOT EXISTS idx_files_identity ON files(root_id, file_id);
CREATE INDEX IF NOT EXISTS idx_files_relpath ON files(root_id, relative_path);

-- Scan runs table
CREATE TABLE IF NOT EXISTS scan_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    root_id INTEGER NOT NULL REFERENCES roots(id) ON DELETE CASCADE,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL DEFAULT 'RUNNING',
    files_discovered INTEGER NOT NULL DEFAULT 0,
    files_inserted INTEGER NOT NULL DEFAULT 0,
    files_updated INTEGER NOT NULL DEFAULT 0,
    files_removed INTEGER NOT NULL DEFAULT 0,
    skipped_directories INTEGER NOT NULL DEFAULT 0,
    errors_count INTEGER NOT NULL DEFAULT 0,
    scan_duration_ms INTEGER DEFAULT 0
);

-- Index metadata
CREATE TABLE IF NOT EXISTS index_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""
