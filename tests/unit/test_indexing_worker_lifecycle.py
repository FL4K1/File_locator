import gc
import sys
import time
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from app.domain.models import RootDirectory, ScanRun
from app.ui.views.roots_view import RootsView
from app.workers.indexing_worker import IndexingWorker, run_indexing_task


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_indexing_worker_signals_and_thread_safety(qapp):
    """Verify IndexingWorker runs without crashing during garbage collection."""
    mock_indexing_service = MagicMock()
    mock_scan_run = MagicMock(spec=ScanRun)
    mock_scan_run.files_discovered = 10
    mock_indexing_service.scan_root.return_value = mock_scan_run

    thread, worker = run_indexing_task(
        indexing_service=mock_indexing_service,
        root_id=42,
    )

    # Force garbage collection multiple times while thread is running
    for _ in range(5):
        gc.collect()
        time.sleep(0.01)

    # Wait for thread to finish cleanly
    thread.wait(3000)

    assert not thread.isRunning()
    mock_indexing_service.scan_root.assert_called_once()


def test_roots_view_active_worker_tracking(qapp):
    """Verify RootsView retains active workers and rejects concurrent duplicate scans."""
    mock_root_service = MagicMock()
    mock_indexing_service = MagicMock()
    mock_sync_service = MagicMock()

    test_root = RootDirectory(
        id=99,
        absolute_path=r"C:\TestFolder",
        display_name="TestFolder",
        filesystem_type="NTFS",
        volume_identity="1234",
        enabled=True,
        synchronization_status="IDLE",
    )
    mock_root_service.get_all_roots.return_value = [test_root]

    view = RootsView(
        root_service=mock_root_service,
        indexing_service=mock_indexing_service,
        sync_service=mock_sync_service,
    )

    # Trigger indexing on root #99
    view._trigger_index(99)

    # Verify root #99 is actively tracked in _active_workers
    assert 99 in view._active_workers
    thread, worker = view._active_workers[99]
    assert thread is not None

    # Triggering again should not create a secondary thread
    view._trigger_index(99)
    assert len(view._active_workers) == 1

    # Stop all workers cleanly
    view.stop_all_workers()
    assert len(view._active_workers) == 0
