import os
import sqlite3
from pathlib import Path
from typing import Dict, Tuple

from app.domain.interfaces import IFileRepository, IRootRepository
from app.infrastructure.database.connection import DatabaseConnectionManager, DatabaseWriter
from app.infrastructure.logging.logger import get_logger

logger = get_logger("maintenance")


class DatabaseMaintenanceService:
    def __init__(
        self,
        conn_manager: DatabaseConnectionManager,
        writer: DatabaseWriter,
        root_repo: IRootRepository,
        file_repo: IFileRepository,
    ):
        self.conn_manager = conn_manager
        self.writer = writer
        self.root_repo = root_repo
        self.file_repo = file_repo

    def run_integrity_check(self) -> Tuple[bool, str]:
        return self.conn_manager.check_integrity()

    def backup_database(self, destination: Path) -> None:
        self.conn_manager.backup_database(destination)

    def wal_checkpoint(self) -> None:
        def _cp(conn: sqlite3.Connection):
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")

        self.writer.execute_write_sync(_cp)
        logger.info("WAL checkpoint completed")

    def vacuum(self) -> None:
        def _vac(conn: sqlite3.Connection):
            conn.execute("VACUUM;")

        self.writer.execute_write_sync(_vac)
        logger.info("Database VACUUM completed")

    def get_storage_stats(self) -> Dict[str, object]:
        db_path = self.conn_manager.db_path
        wal_path = db_path.with_name(f"{db_path.name}-wal")

        db_size = db_path.stat().st_size if db_path.exists() else 0
        wal_size = wal_path.stat().st_size if wal_path.exists() else 0
        total_files = self.file_repo.get_total_indexed_count()
        total_roots = len(self.root_repo.get_all_roots())

        return {
            "db_path": str(db_path),
            "db_size_bytes": db_size,
            "db_size_mb": round(db_size / (1024 * 1024), 2),
            "wal_size_bytes": wal_size,
            "wal_size_mb": round(wal_size / (1024 * 1024), 2),
            "total_files": total_files,
            "total_roots": total_roots,
        }
