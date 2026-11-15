import sqlite3
from datetime import datetime
from typing import Optional

from app.infrastructure.database.schema import CURRENT_SCHEMA_VERSION, INIT_SCHEMA_SQL
from app.infrastructure.logging.logger import get_logger

logger = get_logger("migrations")


def get_schema_version(conn: sqlite3.Connection) -> int:
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='index_metadata'")
        if not cursor.fetchone():
            return 0
        cursor.execute("SELECT value FROM index_metadata WHERE key = 'schema_version'")
        row = cursor.fetchone()
        if row:
            return int(row[0])
    except Exception as e:
        logger.warning(f"Error checking schema version: {e}")
    return 0


def set_schema_version(conn: sqlite3.Connection, version: int) -> None:
    now = datetime.now().isoformat()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO index_metadata (key, value, updated_at)
        VALUES ('schema_version', ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """,
        (str(version), now),
    )


def apply_migrations(conn: sqlite3.Connection) -> None:
    current_v = get_schema_version(conn)
    logger.info(f"Current database schema version: {current_v}, target version: {CURRENT_SCHEMA_VERSION}")

    if current_v == 0:
        logger.info("Initializing fresh database schema...")
        cursor = conn.cursor()
        cursor.executescript(INIT_SCHEMA_SQL)
        set_schema_version(conn, CURRENT_SCHEMA_VERSION)
        conn.commit()
        logger.info(f"Database schema initialized at version {CURRENT_SCHEMA_VERSION}")
    elif current_v < CURRENT_SCHEMA_VERSION:
        logger.info(f"Migrating schema from {current_v} to {CURRENT_SCHEMA_VERSION}")
        cursor = conn.cursor()
        if current_v < 2:
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_files_identity ON files(root_id, file_id);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_files_relpath ON files(root_id, relative_path);")
        set_schema_version(conn, CURRENT_SCHEMA_VERSION)
        conn.commit()
