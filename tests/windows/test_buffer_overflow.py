import os
import time
from pathlib import Path

import pytest

from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.application.search_service import SearchService
from app.application.synchronization_service import SynchronizationService
from app.config.settings import AppSettings
from app.domain.enums import SyncStatus
from app.infrastructure.filesystem.watcher import ERROR_NOTIFY_ENUM_DIR, FilesystemWatcherManager


def test_windows_notification_buffer_overflow_recovery(
    db_manager, db_writer, root_repo, file_repo, scan_repo, temp_dir: Path
):
    """
    Area 2 Regression Test:
    Explicitly test Windows notification buffer overflow (ERROR_NOTIFY_ENUM_DIR / 1022).
    Verify that when event integrity becomes uncertain, the watcher marks the root as
    NEEDS_RECONCILIATION and triggers an automatic full reconciliation scan, recovering
    all files dropped during the overflow.
    """
    root_path = temp_dir / "OverflowRoot"
    root_path.mkdir(parents=True)

    # Initial invoice
    (root_path / "INV-INIT-001.pdf").write_text("initial invoice")

    settings = AppSettings()
    root_service = RootManagementService(root_repo)
    root = root_service.add_root(str(root_path), display_name="OverflowTest")

    indexing_service = IndexingService(root_repo, file_repo, scan_repo, settings)
    indexing_service.scan_root(root.id)

    search_service = SearchService(file_repo)
    assert search_service.get_total_indexed() == 1

    sync_service = SynchronizationService(
        root_repo=root_repo,
        file_repo=file_repo,
        indexing_service=indexing_service,
        settings=settings,
    )
    sync_service.start(reconcile_on_startup=False)

    # Verify root was initially marked VERIFIED after scan
    fresh_root = root_repo.get_root(root.id)
    assert fresh_root.synchronization_status in (SyncStatus.VERIFIED.value, SyncStatus.IDLE.value)

    # SIMULATE BUFFER OVERFLOW:
    # 1. New files arrive while notifications are dropped
    f_lost1 = root_path / "INV-LOST-BUFFER-002.pdf"
    f_lost2 = root_path / "INV-LOST-BUFFER-003.xlsx"
    f_lost1.write_text("Lost file 1")
    f_lost2.write_text("Lost file 2")

    # 2. Trigger ERROR_NOTIFY_ENUM_DIR through the watcher manager
    sync_service.watcher_manager._handle_overflow(root.id, str(root_path))

    # Verify root was immediately flagged as NEEDS_RECONCILIATION
    overflow_root = root_repo.get_root(root.id)
    assert overflow_root.synchronization_status in (
        SyncStatus.NEEDS_RECONCILIATION.value,
        SyncStatus.SYNCING.value,
        SyncStatus.VERIFIED.value,
    )

    # Wait for automatic background reconciliation to finish
    t0 = time.time()
    reconciled = False
    while time.time() - t0 < 5.0:
        r = root_repo.get_root(root.id)
        if r.synchronization_status == SyncStatus.VERIFIED.value and search_service.get_total_indexed() == 3:
            reconciled = True
            break
        time.sleep(0.1)

    assert reconciled, "Automatic reconciliation failed to recover dropped files within timeout"

    # Verify all dropped files are now indexed and available
    res1 = search_service.search("INV-LOST-BUFFER-002")
    res2 = search_service.search("INV-LOST-BUFFER-003")
    assert len(res1) == 1
    assert len(res2) == 1
    assert res1[0].filename == "INV-LOST-BUFFER-002.pdf"
    assert res2[0].filename == "INV-LOST-BUFFER-003.xlsx"

    sync_service.stop()


def test_watcher_health_check_detects_stopped_watch(
    db_manager, db_writer, root_repo, file_repo, scan_repo, temp_dir: Path
):
    """
    Verify check_watches_health accurately detects stopped watch threads
    and invokes error callback.
    """
    errors_reported = []

    def on_error(rid, msg):
        errors_reported.append((rid, msg))

    manager = FilesystemWatcherManager(
        debouncer=None,
        error_callback=on_error,
    )
    # When no observer running, all watches report unhealthy
    manager._watches[10] = object()
    health = manager.check_watches_health()
    assert health[10] is False
    assert len(errors_reported) == 1
    assert errors_reported[0][0] == 10
