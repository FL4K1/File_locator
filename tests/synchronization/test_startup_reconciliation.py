import time
from pathlib import Path

import pytest

from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.application.search_service import SearchService
from app.application.synchronization_service import SynchronizationService
from app.config.settings import AppSettings
from app.domain.enums import FileStatus, SyncStatus
from app.domain.models import RootDirectory


def test_overnight_changes_startup_reconciliation(
    db_manager, db_writer, root_repo, file_repo, scan_repo, temp_dir: Path
):
    # 1. Setup root directory with initial files
    root_path = temp_dir / "OvernightCompany"
    root_path.mkdir(parents=True)
    f1 = root_path / "INV-DAY1-001.pdf"
    f2 = root_path / "INV-DAY1-002.xlsx"
    f1.write_text("day 1 invoice 1")
    f2.write_text("day 1 invoice 2")

    settings = AppSettings()
    root_service = RootManagementService(root_repo)
    root = root_service.add_root(str(root_path), display_name="Overnight")

    indexing_service = IndexingService(root_repo, file_repo, scan_repo, settings)
    indexing_service.scan_root(root.id)

    search_service = SearchService(file_repo)
    assert search_service.get_total_indexed() == 2

    # 2. Simulate application closed overnight
    # Filesystem changes occur while app is offline:
    # - f1 is deleted
    f1.unlink()
    # - f2 is modified
    f2.write_text("day 1 invoice 2 updated content")
    # - f3 is added
    f3 = root_path / "INV-OVERNIGHT-003.pdf"
    f3.write_text("overnight invoice 3")

    # 3. Application starts up next morning
    sync_service = SynchronizationService(
        root_repo=root_repo,
        file_repo=file_repo,
        indexing_service=indexing_service,
        settings=settings,
    )

    # Calling start(reconcile_on_startup=True) immediately marks roots as SYNC_PENDING
    sync_service.start(reconcile_on_startup=True)

    # Verify that before reconciliation thread finishes, existing records were marked STALE
    # (or in reconciliation process)
    root_status = root_repo.get_root(root.id).synchronization_status
    assert root_status in (SyncStatus.SYNC_PENDING.value, SyncStatus.SYNCING.value, SyncStatus.VERIFIED.value)

    # Wait for background reconciliation thread to complete
    if sync_service._reconciliation_thread:
        sync_service._reconciliation_thread.join(timeout=5.0)

    # 4. Verify post-reconciliation state
    reconciled_root = root_repo.get_root(root.id)
    assert reconciled_root.synchronization_status == SyncStatus.VERIFIED.value

    # Verify deleted file was removed
    assert len(search_service.search("INV-DAY1-001")) == 0

    # Verify overnight added file was indexed
    res_f3 = search_service.search("INV-OVERNIGHT-003")
    assert len(res_f3) == 1
    assert res_f3[0].filename == "INV-OVERNIGHT-003.pdf"
    assert res_f3[0].status == FileStatus.AVAILABLE.value

    # Total active files is now 2 (f2 and f3)
    assert search_service.get_total_indexed() == 2

    sync_service.stop()
