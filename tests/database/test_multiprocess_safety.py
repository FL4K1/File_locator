import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from app.domain.enums import SearchMode
from app.domain.models import RootDirectory
from app.infrastructure.database.connection import DatabaseConnectionManager, DatabaseWriter
from app.infrastructure.database.repositories import SqliteFileRepository, SqliteRootRepository
from app.infrastructure.database.schema import CURRENT_SCHEMA_VERSION, INIT_SCHEMA_SQL
from app.main import acquire_single_instance_mutex


def test_single_instance_mutex_detection():
    """
    Area 4: Verify Windows single-instance mutex detects duplicate instances.
    """
    test_mutex_name = f"Local\\TestInvoiceLocatorMutex_{os.getpid()}"
    h1, is_running1 = acquire_single_instance_mutex(test_mutex_name)
    assert is_running1 is False
    assert h1 is not None

    # Attempt to acquire same mutex in same or child process
    h2, is_running2 = acquire_single_instance_mutex(test_mutex_name)
    assert is_running2 is True

    import ctypes
    kernel32 = ctypes.WinDLL("kernel32")
    if h1:
        kernel32.CloseHandle(h1)
    if h2:
        kernel32.CloseHandle(h2)


def test_concurrent_multiprocess_database_access(temp_dir: Path):
    """
    Area 4: Launch two separate OS Python processes accessing the same SQLite database
    simultaneously, performing concurrent writes and searches, and verify database integrity.
    """
    db_path = temp_dir / "multiprocess_test.db"

    # Initialize schema
    conn_mgr = DatabaseConnectionManager(db_path)
    writer = DatabaseWriter(conn_mgr)
    writer.start()
    root_repo = SqliteRootRepository(conn_mgr, writer)
    root1 = root_repo.add_root(
        RootDirectory(id=None, absolute_path=str(temp_dir / "P1"), display_name="P1", filesystem_type="NTFS", volume_identity="1", enabled=True, synchronization_status="IDLE")
    )
    root2 = root_repo.add_root(
        RootDirectory(id=None, absolute_path=str(temp_dir / "P2"), display_name="P2", filesystem_type="NTFS", volume_identity="2", enabled=True, synchronization_status="IDLE")
    )
    writer.stop()

    # Worker script code executed by independent processes
    worker_script = f"""
import sys, os, time
from app.domain.models import IndexedFile
from app.infrastructure.database.connection import DatabaseConnectionManager, DatabaseWriter
from app.infrastructure.database.repositories import SqliteFileRepository

db_path = r"{str(db_path)}"
proc_id = int(sys.argv[1])
root_id = int(sys.argv[2])

conn_mgr = DatabaseConnectionManager(db_path)
writer = DatabaseWriter(conn_mgr)
writer.start()
repo = SqliteFileRepository(conn_mgr, writer)

batch = []
now_iso = time.strftime("%Y-%m-%dT%H:%M:%S")
for i in range(500):
    fn = f"INV-PROC{{proc_id}}-{{i:04d}}.pdf"
    stem = f"inv-proc{{proc_id}}-{{i:04d}}"
    batch.append(IndexedFile(
        id=None,
        root_id=root_id,
        filename=fn,
        normalized_filename=fn.lower(),
        normalized_stem=stem,
        extension=".pdf",
        relative_path=f"batch_{{proc_id}}\\\\{{fn}}",
        file_size=100,
        modified_at_ns=int(time.time()*1e9),
        volume_id=None,
        file_id=None,
        last_seen_scan_id=None,
        status="AVAILABLE",
        indexed_at=now_iso,
        updated_at=now_iso,
    ))
    if len(batch) >= 100:
        repo.batch_upsert(batch)
        batch = []

if batch:
    repo.batch_upsert(batch)

writer.stop()
"""

    worker_file = temp_dir / "worker.py"
    worker_file.write_text(worker_script)

    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent.parent)

    # Launch Process 1 and Process 2 simultaneously
    p1 = subprocess.Popen([sys.executable, str(worker_file), "1", str(root1)], env=env)
    p2 = subprocess.Popen([sys.executable, str(worker_file), "2", str(root2)], env=env)

    # Wait for both processes
    out1 = p1.wait(timeout=15.0)
    out2 = p2.wait(timeout=15.0)

    assert out1 == 0, f"Process 1 failed with exit code {out1}"
    assert out2 == 0, f"Process 2 failed with exit code {out2}"

    # Verify database integrity and total record count
    verify_mgr = DatabaseConnectionManager(db_path)
    is_valid, msg = verify_mgr.check_integrity()
    assert is_valid is True, f"Database failed PRAGMA integrity_check: {msg}"
    assert msg == "ok"

    verify_writer = DatabaseWriter(verify_mgr)
    verify_writer.start()
    verify_repo = SqliteFileRepository(verify_mgr, verify_writer)

    total_indexed = verify_repo.get_total_indexed_count()
    assert total_indexed == 1000, f"Expected 1000 total files from two processes, got {total_indexed}"

    # Verify both processes' records are searchable
    from app.application.search_service import SearchService
    searcher = SearchService(verify_repo)
    res_p1 = searcher.search("INV-PROC1-0050")
    res_p2 = searcher.search("INV-PROC2-0050")

    assert len(res_p1) == 1
    assert len(res_p2) == 1
    assert res_p1[0].filename == "INV-PROC1-0050.pdf"
    assert res_p2[0].filename == "INV-PROC2-0050.pdf"

    verify_writer.stop()
