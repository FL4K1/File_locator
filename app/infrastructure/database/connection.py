import queue
import sqlite3
import threading
from concurrent.futures import Future
from pathlib import Path
from typing import Any, Callable, Optional, Tuple

from app.infrastructure.database.migrations import apply_migrations
from app.infrastructure.logging.logger import get_logger

logger = get_logger("database")


class DatabaseConnectionManager:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()

    def _init_database(self) -> None:
        conn = self.create_connection(is_writer=True)
        try:
            apply_migrations(conn)
        finally:
            conn.close()

    def create_connection(self, is_writer: bool = False) -> sqlite3.Connection:
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=10.0,
            check_same_thread=False,
            isolation_level=None if is_writer else "DEFERRED",
        )
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("PRAGMA journal_mode = WAL;")
        cursor.execute("PRAGMA synchronous = NORMAL;")
        cursor.execute("PRAGMA foreign_keys = ON;")
        cursor.execute("PRAGMA busy_timeout = 5000;")
        cursor.execute("PRAGMA cache_size = -64000;")  # 64MB cache
        if not is_writer:
            cursor.execute("PRAGMA query_only = ON;")
        return conn

    def check_integrity(self) -> Tuple[bool, str]:
        conn = self.create_connection(is_writer=False)
        try:
            cursor = conn.cursor()
            cursor.execute("PRAGMA integrity_check;")
            row = cursor.fetchone()
            if row and row[0] == "ok":
                return True, "ok"
            return False, str(row[0]) if row else "unknown failure"
        except Exception as e:
            return False, str(e)
        finally:
            conn.close()

    def backup_database(self, backup_path: Path) -> None:
        backup_path = Path(backup_path)
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        src_conn = self.create_connection(is_writer=False)
        dest_conn = sqlite3.connect(str(backup_path))
        try:
            with dest_conn:
                src_conn.backup(dest_conn, pages=100)
            logger.info(f"Database backed up successfully to {backup_path}")
        finally:
            src_conn.close()
            dest_conn.close()


class DatabaseWriter:
    """
    Dedicated single-writer background processor to ensure serialized,
    deadlock-free SQLite write transactions.
    """

    def __init__(self, connection_manager: DatabaseConnectionManager, queue_size: int = 1000):
        self.connection_manager = connection_manager
        self.queue: queue.Queue = queue.Queue(maxsize=queue_size)
        self.worker_thread: Optional[threading.Thread] = None
        self.running = False
        self._stop_event = threading.Event()

    def start(self) -> None:
        if self.running:
            return
        self.running = True
        self._stop_event.clear()
        self.worker_thread = threading.Thread(
            target=self._writer_loop, name="DBWriterThread", daemon=True
        )
        self.worker_thread.start()
        logger.info("Database writer thread started")

    def stop(self) -> None:
        if not self.running:
            return
        self.running = False
        self._stop_event.set()
        # Enqueue sentinel to unblock worker
        self.queue.put(None)
        if self.worker_thread and self.worker_thread.is_alive():
            self.worker_thread.join(timeout=5.0)
        logger.info("Database writer thread stopped")

    def execute_write(self, write_func: Callable[[sqlite3.Connection], Any]) -> Future:
        """Enqueue a write task and return a Future for the result."""
        future: Future = Future()
        self.queue.put((write_func, future))
        return future

    def execute_write_sync(self, write_func: Callable[[sqlite3.Connection], Any], timeout: float = 30.0) -> Any:
        """Enqueue and synchronously await result."""
        future = self.execute_write(write_func)
        return future.result(timeout=timeout)

    def _writer_loop(self) -> None:
        conn = self.connection_manager.create_connection(is_writer=True)
        try:
            while not self._stop_event.is_set():
                try:
                    item = self.queue.get(timeout=0.5)
                except queue.Empty:
                    continue

                if item is None:
                    break

                func, future = item
                try:
                    conn.execute("BEGIN IMMEDIATE;")
                    result = func(conn)
                    conn.execute("COMMIT;")
                    future.set_result(result)
                except Exception as e:
                    try:
                        conn.execute("ROLLBACK;")
                    except Exception:
                        pass
                    logger.error(f"Write operation failed: {e}", exc_info=True)
                    future.set_exception(e)
                finally:
                    self.queue.task_done()
        finally:
            conn.close()
            logger.info("Database writer connection closed")
