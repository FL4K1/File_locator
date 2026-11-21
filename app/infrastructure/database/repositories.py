import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from app.domain.enums import FileStatus, MatchType, ScanStatus, SearchMode, SyncStatus
from app.domain.interfaces import IFileRepository, IRootRepository, IScanRunRepository
from app.domain.models import IndexedFile, RootDirectory, ScanRun, SearchQuery, SearchResult
from app.infrastructure.database.connection import DatabaseConnectionManager, DatabaseWriter
from app.infrastructure.logging.logger import get_logger

logger = get_logger("repositories")


class SqliteRootRepository(IRootRepository):
    def __init__(self, conn_manager: DatabaseConnectionManager, writer: DatabaseWriter):
        self.conn_manager = conn_manager
        self.writer = writer

    def add_root(self, root: RootDirectory) -> int:
        def _write(conn: sqlite3.Connection) -> int:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO roots (
                    absolute_path, display_name, filesystem_type, volume_identity,
                    enabled, created_at, last_successful_scan, synchronization_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    root.absolute_path,
                    root.display_name,
                    root.filesystem_type,
                    root.volume_identity,
                    1 if root.enabled else 0,
                    root.created_at,
                    root.last_successful_scan,
                    root.synchronization_status,
                ),
            )
            root_id = cursor.lastrowid
            assert root_id is not None
            return root_id

        return self.writer.execute_write_sync(_write)

    def get_root(self, root_id: int) -> Optional[RootDirectory]:
        conn = self.conn_manager.create_connection(is_writer=False)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, absolute_path, display_name, filesystem_type, volume_identity,
                       enabled, created_at, last_successful_scan, synchronization_status
                FROM roots WHERE id = ?
                """,
                (root_id,),
            )
            row = cursor.fetchone()
            if row:
                return RootDirectory(
                    id=row["id"],
                    absolute_path=row["absolute_path"],
                    display_name=row["display_name"],
                    filesystem_type=row["filesystem_type"],
                    volume_identity=row["volume_identity"],
                    enabled=bool(row["enabled"]),
                    created_at=row["created_at"],
                    last_successful_scan=row["last_successful_scan"],
                    synchronization_status=row["synchronization_status"],
                )
            return None
        finally:
            conn.close()

    def get_root_by_path(self, absolute_path: str) -> Optional[RootDirectory]:
        conn = self.conn_manager.create_connection(is_writer=False)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, absolute_path, display_name, filesystem_type, volume_identity,
                       enabled, created_at, last_successful_scan, synchronization_status
                FROM roots WHERE absolute_path = ?
                """,
                (str(Path(absolute_path).resolve()),),
            )
            row = cursor.fetchone()
            if row:
                return RootDirectory(
                    id=row["id"],
                    absolute_path=row["absolute_path"],
                    display_name=row["display_name"],
                    filesystem_type=row["filesystem_type"],
                    volume_identity=row["volume_identity"],
                    enabled=bool(row["enabled"]),
                    created_at=row["created_at"],
                    last_successful_scan=row["last_successful_scan"],
                    synchronization_status=row["synchronization_status"],
                )
            return None
        finally:
            conn.close()

    def get_all_roots(self) -> List[RootDirectory]:
        conn = self.conn_manager.create_connection(is_writer=False)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, absolute_path, display_name, filesystem_type, volume_identity,
                       enabled, created_at, last_successful_scan, synchronization_status
                FROM roots ORDER BY id ASC
                """
            )
            results = []
            for row in cursor.fetchall():
                results.append(
                    RootDirectory(
                        id=row["id"],
                        absolute_path=row["absolute_path"],
                        display_name=row["display_name"],
                        filesystem_type=row["filesystem_type"],
                        volume_identity=row["volume_identity"],
                        enabled=bool(row["enabled"]),
                        created_at=row["created_at"],
                        last_successful_scan=row["last_successful_scan"],
                        synchronization_status=row["synchronization_status"],
                    )
                )
            return results
        finally:
            conn.close()

    def update_root(self, root: RootDirectory) -> None:
        def _write(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                UPDATE roots SET
                    display_name = ?,
                    filesystem_type = ?,
                    volume_identity = ?,
                    enabled = ?,
                    last_successful_scan = ?,
                    synchronization_status = ?
                WHERE id = ?
                """,
                (
                    root.display_name,
                    root.filesystem_type,
                    root.volume_identity,
                    1 if root.enabled else 0,
                    root.last_successful_scan,
                    root.synchronization_status,
                    root.id,
                ),
            )

        self.writer.execute_write_sync(_write)

    def delete_root(self, root_id: int) -> None:
        def _write(conn: sqlite3.Connection) -> None:
            conn.execute("DELETE FROM roots WHERE id = ?", (root_id,))

        self.writer.execute_write_sync(_write)


class SqliteScanRunRepository(IScanRunRepository):
    def __init__(self, conn_manager: DatabaseConnectionManager, writer: DatabaseWriter):
        self.conn_manager = conn_manager
        self.writer = writer

    def create_scan_run(self, root_id: int) -> int:
        def _write(conn: sqlite3.Connection) -> int:
            now = datetime.now().isoformat()
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO scan_runs (root_id, started_at, status)
                VALUES (?, ?, ?)
                """,
                (root_id, now, ScanStatus.RUNNING.value),
            )
            scan_id = cursor.lastrowid
            assert scan_id is not None
            return scan_id

        return self.writer.execute_write_sync(_write)

    def update_scan_run(self, scan_run: ScanRun) -> None:
        def _write(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                UPDATE scan_runs SET
                    completed_at = ?,
                    status = ?,
                    files_discovered = ?,
                    files_inserted = ?,
                    files_updated = ?,
                    files_removed = ?,
                    skipped_directories = ?,
                    errors_count = ?,
                    scan_duration_ms = ?
                WHERE id = ?
                """,
                (
                    scan_run.completed_at,
                    scan_run.status,
                    scan_run.files_discovered,
                    scan_run.files_inserted,
                    scan_run.files_updated,
                    scan_run.files_removed,
                    scan_run.skipped_directories,
                    scan_run.errors_count,
                    scan_run.scan_duration_ms,
                    scan_run.id,
                ),
            )

        self.writer.execute_write_sync(_write)

    def get_scan_run(self, scan_id: int) -> Optional[ScanRun]:
        conn = self.conn_manager.create_connection(is_writer=False)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, root_id, started_at, completed_at, status,
                       files_discovered, files_inserted, files_updated, files_removed,
                       skipped_directories, errors_count, scan_duration_ms
                FROM scan_runs WHERE id = ?
                """,
                (scan_id,),
            )
            row = cursor.fetchone()
            if row:
                return ScanRun(
                    id=row["id"],
                    root_id=row["root_id"],
                    started_at=row["started_at"],
                    completed_at=row["completed_at"],
                    status=row["status"],
                    files_discovered=row["files_discovered"],
                    files_inserted=row["files_inserted"],
                    files_updated=row["files_updated"],
                    files_removed=row["files_removed"],
                    skipped_directories=row["skipped_directories"],
                    errors_count=row["errors_count"],
                    scan_duration_ms=row["scan_duration_ms"],
                )
            return None
        finally:
            conn.close()

    def get_latest_scan_for_root(self, root_id: int) -> Optional[ScanRun]:
        conn = self.conn_manager.create_connection(is_writer=False)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, root_id, started_at, completed_at, status,
                       files_discovered, files_inserted, files_updated, files_removed,
                       skipped_directories, errors_count, scan_duration_ms
                FROM scan_runs WHERE root_id = ?
                ORDER BY id DESC LIMIT 1
                """,
                (root_id,),
            )
            row = cursor.fetchone()
            if row:
                return ScanRun(
                    id=row["id"],
                    root_id=row["root_id"],
                    started_at=row["started_at"],
                    completed_at=row["completed_at"],
                    status=row["status"],
                    files_discovered=row["files_discovered"],
                    files_inserted=row["files_inserted"],
                    files_updated=row["files_updated"],
                    files_removed=row["files_removed"],
                    skipped_directories=row["skipped_directories"],
                    errors_count=row["errors_count"],
                    scan_duration_ms=row["scan_duration_ms"],
                )
            return None
        finally:
            conn.close()


class SqliteFileRepository(IFileRepository):
    def __init__(self, conn_manager: DatabaseConnectionManager, writer: DatabaseWriter):
        self.conn_manager = conn_manager
        self.writer = writer

    def batch_upsert(self, files: List[IndexedFile]) -> Tuple[int, int]:
        if not files:
            return (0, 0)

        def _write(conn: sqlite3.Connection) -> Tuple[int, int]:
            cursor = conn.cursor()
            sql = """
            INSERT INTO files (
                root_id, filename, normalized_filename, normalized_stem,
                extension, relative_path, file_size, modified_at_ns,
                volume_id, file_id, last_seen_scan_id, status, indexed_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(root_id, relative_path) DO UPDATE SET
                filename = excluded.filename,
                normalized_filename = excluded.normalized_filename,
                normalized_stem = excluded.normalized_stem,
                extension = excluded.extension,
                file_size = CASE WHEN excluded.modified_at_ns >= files.modified_at_ns THEN excluded.file_size ELSE files.file_size END,
                modified_at_ns = CASE WHEN excluded.modified_at_ns >= files.modified_at_ns THEN excluded.modified_at_ns ELSE files.modified_at_ns END,
                volume_id = COALESCE(excluded.volume_id, files.volume_id),
                file_id = COALESCE(excluded.file_id, files.file_id),
                last_seen_scan_id = COALESCE(excluded.last_seen_scan_id, files.last_seen_scan_id),
                status = excluded.status,
                updated_at = CASE WHEN excluded.modified_at_ns >= files.modified_at_ns THEN excluded.updated_at ELSE files.updated_at END
            """
            rows = [
                (
                    f.root_id,
                    f.filename,
                    f.normalized_filename,
                    f.normalized_stem,
                    f.extension,
                    f.relative_path,
                    f.file_size,
                    f.modified_at_ns,
                    f.volume_id,
                    f.file_id,
                    f.last_seen_scan_id,
                    f.status,
                    f.indexed_at,
                    f.updated_at,
                )
                for f in files
            ]
            cursor.executemany(sql, rows)
            # Total rows affected
            affected = cursor.rowcount
            return (affected, len(files))

        return self.writer.execute_write_sync(_write)

    def search(self, query: SearchQuery) -> List[SearchResult]:
        term = query.normalized_term.strip().lower()
        if not term:
            return []

        conn = self.conn_manager.create_connection(is_writer=False)
        try:
            cursor = conn.cursor()

            ext_filter_sql = ""
            ext_params: list = []

            if query.extension_filter:
                ext_placeholders = ",".join("?" for _ in query.extension_filter)
                ext_filter_sql = f"AND f.extension IN ({ext_placeholders})"
                ext_params.extend([ext.lower() for ext in query.extension_filter])

            if query.mode == SearchMode.EXACT:
                sql = f"""
                SELECT
                    f.id as file_id,
                    f.root_id,
                    r.absolute_path as root_path,
                    f.filename,
                    f.extension,
                    f.relative_path,
                    f.file_size,
                    f.modified_at_ns,
                    f.status,
                    CASE
                        WHEN f.normalized_filename = ? COLLATE NOCASE THEN 1
                        ELSE 2
                    END as match_rank
                FROM files f
                JOIN roots r ON f.root_id = r.id
                WHERE r.enabled = 1
                  AND (
                      f.normalized_filename = ? COLLATE NOCASE
                      OR f.normalized_stem = ? COLLATE NOCASE
                  )
                  {ext_filter_sql}
                ORDER BY match_rank ASC, f.filename ASC
                LIMIT ? OFFSET ?
                """
                query_params = [
                    term,          # CASE
                    term, term,    # WHERE
                ]
                query_params.extend(ext_params)
                query_params.extend([query.limit, query.offset])

            elif query.mode == SearchMode.PREFIX:
                prefix_param = f"{term}%"
                sql = f"""
                SELECT
                    f.id as file_id,
                    f.root_id,
                    r.absolute_path as root_path,
                    f.filename,
                    f.extension,
                    f.relative_path,
                    f.file_size,
                    f.modified_at_ns,
                    f.status,
                    CASE
                        WHEN f.normalized_filename = ? COLLATE NOCASE THEN 1
                        WHEN f.normalized_stem = ? COLLATE NOCASE THEN 2
                        ELSE 3
                    END as match_rank
                FROM files f
                JOIN roots r ON f.root_id = r.id
                WHERE r.enabled = 1
                  AND (
                      f.normalized_filename = ? COLLATE NOCASE
                      OR f.normalized_stem = ? COLLATE NOCASE
                      OR f.normalized_stem LIKE ?
                      OR f.normalized_filename LIKE ?
                  )
                  {ext_filter_sql}
                ORDER BY match_rank ASC, f.filename ASC
                LIMIT ? OFFSET ?
                """
                query_params = [
                    term, term,                     # CASE
                    term, term, prefix_param, prefix_param,  # WHERE (bound prefix parameters enable B-Tree MULTI-INDEX OR)
                ]
                query_params.extend(ext_params)
                query_params.extend([query.limit, query.offset])

            else:
                prefix_param = f"{term}%"
                substr_param = f"%{term}%"
                sql = f"""
                SELECT
                    f.id as file_id,
                    f.root_id,
                    r.absolute_path as root_path,
                    f.filename,
                    f.extension,
                    f.relative_path,
                    f.file_size,
                    f.modified_at_ns,
                    f.status,
                    CASE
                        WHEN f.normalized_filename = ? COLLATE NOCASE THEN 1
                        WHEN f.normalized_stem = ? COLLATE NOCASE THEN 2
                        WHEN f.normalized_stem LIKE ? OR f.normalized_filename LIKE ? THEN 3
                        ELSE 4
                    END as match_rank
                FROM files f
                JOIN roots r ON f.root_id = r.id
                WHERE r.enabled = 1
                  AND (
                      f.normalized_filename = ? COLLATE NOCASE
                      OR f.normalized_stem = ? COLLATE NOCASE
                      OR f.normalized_stem LIKE ?
                      OR f.normalized_filename LIKE ?
                      OR f.normalized_filename LIKE ?
                  )
                  {ext_filter_sql}
                ORDER BY match_rank ASC, f.filename ASC
                LIMIT ? OFFSET ?
                """
                query_params = [
                    term, term, prefix_param, prefix_param,  # CASE
                    term, term, prefix_param, prefix_param, substr_param,  # WHERE
                ]
                query_params.extend(ext_params)
                query_params.extend([query.limit, query.offset])

            cursor.execute(sql, query_params)
            rows = cursor.fetchall()

            # Resilient multi-token fallback for SearchMode.ALL
            if not rows and query.mode == SearchMode.ALL:
                tokens = [t.strip() for t in term.split() if t.strip()]
                if len(tokens) > 1:
                    # Stage 1: All tokens present in filename in any order
                    token_clauses = " AND ".join("f.normalized_filename LIKE ?" for _ in tokens)
                    token_params = [f"%{tok}%" for tok in tokens]
                    sql_tokens = f"""
                    SELECT
                        f.id as file_id,
                        f.root_id,
                        r.absolute_path as root_path,
                        f.filename,
                        f.extension,
                        f.relative_path,
                        f.file_size,
                        f.modified_at_ns,
                        f.status,
                        4 as match_rank
                    FROM files f
                    JOIN roots r ON f.root_id = r.id
                    WHERE r.enabled = 1
                      AND ({token_clauses})
                      {ext_filter_sql}
                    ORDER BY f.filename ASC
                    LIMIT ? OFFSET ?
                    """
                    all_params = list(token_params) + ext_params + [query.limit, query.offset]
                    cursor.execute(sql_tokens, all_params)
                    rows = cursor.fetchall()

                # Stage 2: Resilient partial-token matching (handles single-word typos in multi-term queries)
                if not rows and len(tokens) >= 3:
                    score_expr = " + ".join(
                        "(CASE WHEN f.normalized_filename LIKE ? THEN 1 ELSE 0 END)" for _ in tokens
                    )
                    min_match = max(2, len(tokens) - 1)
                    token_params = [f"%{tok}%" for tok in tokens]
                    sql_fuzzy = f"""
                    SELECT
                        f.id as file_id,
                        f.root_id,
                        r.absolute_path as root_path,
                        f.filename,
                        f.extension,
                        f.relative_path,
                        f.file_size,
                        f.modified_at_ns,
                        f.status,
                        ({score_expr}) as token_score,
                        4 as match_rank
                    FROM files f
                    JOIN roots r ON f.root_id = r.id
                    WHERE r.enabled = 1
                      AND ({score_expr}) >= {min_match}
                      {ext_filter_sql}
                    ORDER BY token_score DESC, f.filename ASC
                    LIMIT ? OFFSET ?
                    """
                    fuzzy_params = list(token_params) * 2 + ext_params + [query.limit, query.offset]
                    cursor.execute(sql_fuzzy, fuzzy_params)
                    rows = cursor.fetchall()

            results: List[SearchResult] = []
            for row in rows:
                rank_val = row["match_rank"]
                if rank_val == 1:
                    match_type = MatchType.EXACT_FILENAME
                elif rank_val == 2:
                    match_type = MatchType.EXACT_STEM
                elif rank_val == 3:
                    match_type = MatchType.PREFIX
                else:
                    match_type = MatchType.CONTAINS

                root_p = row["root_path"]
                rel_p = row["relative_path"]
                abs_path = os.path.normpath(os.path.join(root_p, rel_p))

                results.append(
                    SearchResult(
                        file_id=row["file_id"],
                        root_id=row["root_id"],
                        root_path=root_p,
                        filename=row["filename"],
                        extension=row["extension"],
                        relative_path=rel_p,
                        absolute_path=abs_path,
                        file_size=row["file_size"],
                        modified_at_ns=row["modified_at_ns"],
                        match_type=match_type,
                        status=row["status"],
                    )
                )
            return results
        finally:
            conn.close()

    def get_file_by_id(self, file_id: int) -> Optional[IndexedFile]:
        conn = self.conn_manager.create_connection(is_writer=False)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, root_id, filename, normalized_filename, normalized_stem,
                       extension, relative_path, file_size, modified_at_ns,
                       volume_id, file_id, last_seen_scan_id, status, indexed_at, updated_at
                FROM files WHERE id = ?
                """,
                (file_id,),
            )
            row = cursor.fetchone()
            if row:
                return IndexedFile(
                    id=row["id"],
                    root_id=row["root_id"],
                    filename=row["filename"],
                    normalized_filename=row["normalized_filename"],
                    normalized_stem=row["normalized_stem"],
                    extension=row["extension"],
                    relative_path=row["relative_path"],
                    file_size=row["file_size"],
                    modified_at_ns=row["modified_at_ns"],
                    volume_id=row["volume_id"],
                    file_id=row["file_id"],
                    last_seen_scan_id=row["last_seen_scan_id"],
                    status=row["status"],
                    indexed_at=row["indexed_at"],
                    updated_at=row["updated_at"],
                )
            return None
        finally:
            conn.close()

    def get_file_by_path(self, root_id: int, relative_path: str) -> Optional[IndexedFile]:
        conn = self.conn_manager.create_connection(is_writer=False)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, root_id, filename, normalized_filename, normalized_stem,
                       extension, relative_path, file_size, modified_at_ns,
                       volume_id, file_id, last_seen_scan_id, status, indexed_at, updated_at
                FROM files WHERE root_id = ? AND relative_path = ?
                """,
                (root_id, relative_path),
            )
            row = cursor.fetchone()
            if row:
                return IndexedFile(
                    id=row["id"],
                    root_id=row["root_id"],
                    filename=row["filename"],
                    normalized_filename=row["normalized_filename"],
                    normalized_stem=row["normalized_stem"],
                    extension=row["extension"],
                    relative_path=row["relative_path"],
                    file_size=row["file_size"],
                    modified_at_ns=row["modified_at_ns"],
                    volume_id=row["volume_id"],
                    file_id=row["file_id"],
                    last_seen_scan_id=row["last_seen_scan_id"],
                    status=row["status"],
                    indexed_at=row["indexed_at"],
                    updated_at=row["updated_at"],
                )
            return None
        finally:
            conn.close()

    def get_file_by_file_id(self, root_id: int, file_id: str) -> Optional[IndexedFile]:
        conn = self.conn_manager.create_connection(is_writer=False)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, root_id, filename, normalized_filename, normalized_stem,
                       extension, relative_path, file_size, modified_at_ns,
                       volume_id, file_id, last_seen_scan_id, status, indexed_at, updated_at
                FROM files WHERE root_id = ? AND file_id = ?
                LIMIT 1
                """,
                (root_id, file_id),
            )
            row = cursor.fetchone()
            if row:
                return IndexedFile(
                    id=row["id"],
                    root_id=row["root_id"],
                    filename=row["filename"],
                    normalized_filename=row["normalized_filename"],
                    normalized_stem=row["normalized_stem"],
                    extension=row["extension"],
                    relative_path=row["relative_path"],
                    file_size=row["file_size"],
                    modified_at_ns=row["modified_at_ns"],
                    volume_id=row["volume_id"],
                    file_id=row["file_id"],
                    last_seen_scan_id=row["last_seen_scan_id"],
                    status=row["status"],
                    indexed_at=row["indexed_at"],
                    updated_at=row["updated_at"],
                )
            return None
        finally:
            conn.close()

    def update_relative_paths_prefix(self, root_id: int, old_prefix: str, new_prefix: str) -> int:
        def _write(conn: sqlite3.Connection) -> int:
            now = datetime.now().isoformat()
            cursor = conn.cursor()
            clean_old = old_prefix.rstrip("\\/")
            clean_new = new_prefix.rstrip("\\/")
            old_p = clean_old + "\\"
            new_p = clean_new + "\\"

            # Find and update matching files (both exact matches and nested children)
            cursor.execute(
                """
                UPDATE files
                SET relative_path = CASE
                    WHEN relative_path = ? THEN ?
                    ELSE ? || substr(relative_path, ?)
                END,
                updated_at = ?
                WHERE root_id = ? AND (relative_path = ? OR relative_path LIKE ? || '%')
                """,
                (clean_old, clean_new, new_p, len(old_p) + 1, now, root_id, clean_old, old_p),
            )
            return cursor.rowcount

        return self.writer.execute_write_sync(_write)

    def delete_by_relative_path_prefix(self, root_id: int, prefix: str) -> int:
        def _write(conn: sqlite3.Connection) -> int:
            cursor = conn.cursor()
            p = prefix.rstrip("\\/") + "\\"
            cursor.execute(
                "DELETE FROM files WHERE root_id = ? AND (relative_path = ? OR relative_path LIKE ? || '%')",
                (root_id, prefix, p),
            )
            return cursor.rowcount

        return self.writer.execute_write_sync(_write)

    def mark_all_files_status(self, root_id: int, status: str) -> None:
        def _write(conn: sqlite3.Connection) -> None:
            now = datetime.now().isoformat()
            conn.execute(
                "UPDATE files SET status = ?, updated_at = ? WHERE root_id = ?",
                (status, now, root_id),
            )

        self.writer.execute_write_sync(_write)

    def mark_files_status(self, file_ids: List[int], status: str) -> None:
        if not file_ids:
            return

        def _write(conn: sqlite3.Connection) -> None:
            now = datetime.now().isoformat()
            cursor = conn.cursor()
            placeholders = ",".join("?" for _ in file_ids)
            cursor.execute(
                f"UPDATE files SET status = ?, updated_at = ? WHERE id IN ({placeholders})",
                [status, now] + file_ids,
            )

        self.writer.execute_write_sync(_write)

    def delete_by_root_and_relpath(self, root_id: int, relative_path: str) -> bool:
        def _write(conn: sqlite3.Connection) -> bool:
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM files WHERE root_id = ? AND relative_path = ?",
                (root_id, relative_path),
            )
            return cursor.rowcount > 0

        return self.writer.execute_write_sync(_write)

    def delete_missing_files_for_scan(self, root_id: int, scan_id: int) -> int:
        def _write(conn: sqlite3.Connection) -> int:
            cursor = conn.cursor()
            # 1. Fetch root absolute path
            cursor.execute("SELECT absolute_path FROM roots WHERE id = ?", (root_id,))
            root_row = cursor.fetchone()
            root_path = root_row["absolute_path"] if root_row else None

            # 2. Find candidate missing files for this root that were not visited in this scan
            cursor.execute(
                """
                SELECT id, relative_path
                FROM files
                WHERE root_id = ? AND (last_seen_scan_id IS NULL OR last_seen_scan_id != ?)
                """,
                (root_id, scan_id),
            )
            candidates = cursor.fetchall()
            if not candidates:
                return 0

            to_delete_ids = []
            to_preserve_ids = []

            for row in candidates:
                f_id = row["id"]
                rel_p = row["relative_path"]
                if root_path:
                    abs_p = os.path.join(root_path, rel_p)
                    # Verify physical existence on disk
                    if os.path.exists(abs_p):
                        # File actually exists on disk (e.g. Added or modified concurrently during scan)
                        to_preserve_ids.append(f_id)
                        continue
                # File does not exist on disk
                to_delete_ids.append(f_id)

            # Re-validate preserved files so they are confirmed for this scan
            if to_preserve_ids:
                now_iso = datetime.now().isoformat()
                placeholders = ",".join("?" for _ in to_preserve_ids)
                cursor.execute(
                    f"UPDATE files SET last_seen_scan_id = ?, status = 'AVAILABLE', updated_at = ? WHERE id IN ({placeholders})",
                    [scan_id, now_iso] + to_preserve_ids,
                )

            # Safely delete genuinely absent files
            deleted_count = 0
            if to_delete_ids:
                placeholders = ",".join("?" for _ in to_delete_ids)
                cursor.execute(
                    f"DELETE FROM files WHERE id IN ({placeholders})",
                    to_delete_ids,
                )
                deleted_count = cursor.rowcount

            return deleted_count

        return self.writer.execute_write_sync(_write)

    def get_total_indexed_count(self) -> int:
        conn = self.conn_manager.create_connection(is_writer=False)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM files WHERE status = 'AVAILABLE'")
            row = cursor.fetchone()
            return int(row[0]) if row else 0
        finally:
            conn.close()
