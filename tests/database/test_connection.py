import threading
import pytest

from app.infrastructure.database.connection import DatabaseConnectionManager, DatabaseWriter


def test_database_initialization_and_wal(db_manager):
    conn = db_manager.create_connection(is_writer=False)
    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA journal_mode;")
        row = cursor.fetchone()
        assert row[0].lower() == "wal"

        cursor.execute("PRAGMA foreign_keys;")
        assert cursor.fetchone()[0] == 1
    finally:
        conn.close()


def test_database_integrity_check(db_manager):
    ok, msg = db_manager.check_integrity()
    assert ok is True
    assert msg == "ok"


def test_writer_thread_execution(db_manager, db_writer):
    def _write_op(conn):
        conn.execute("INSERT INTO index_metadata (key, value, updated_at) VALUES ('test_key', 'test_val', '2026')")
        return "success"

    res = db_writer.execute_write_sync(_write_op)
    assert res == "success"

    # Verify reader can immediately read the written record
    conn = db_manager.create_connection(is_writer=False)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM index_metadata WHERE key = 'test_key'")
        row = cursor.fetchone()
        assert row is not None
        assert row[0] == "test_val"
    finally:
        conn.close()


def test_concurrent_readers_during_writer(db_manager, db_writer):
    # Test that multiple reader threads can execute concurrently without lock errors
    def read_task():
        for _ in range(10):
            conn = db_manager.create_connection(is_writer=False)
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM index_metadata")
                cursor.fetchone()
            finally:
                conn.close()

    threads = [threading.Thread(target=read_task) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
