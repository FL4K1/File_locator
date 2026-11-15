import os
import shutil
from pathlib import Path

import pytest

from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.application.search_service import SearchService
from app.domain.models import RootDirectory
from app.infrastructure.synchronization.event_processor import DebouncedEvent
from app.infrastructure.synchronization.reconciliation import IncrementalReconciler


def test_directory_move_updates_nested_files(root_repo, file_repo, scan_repo, temp_dir: Path):
    root_path = temp_dir / "MoveRoot"
    old_dir = root_path / "Drafts_2026"
    old_dir.mkdir(parents=True)

    # 3 invoices inside the directory
    (old_dir / "INV-DRAFT-01.pdf").write_text("1")
    (old_dir / "INV-DRAFT-02.xlsx").write_text("2")
    (old_dir / "INV-DRAFT-03.pdf").write_text("3")

    root_service = RootManagementService(root_repo)
    root = root_service.add_root(str(root_path), display_name="Move Root")

    indexing_service = IndexingService(root_repo, file_repo, scan_repo)
    indexing_service.scan_root(root.id)

    search_service = SearchService(file_repo)
    assert search_service.get_total_indexed() == 3

    # Now simulate moving Drafts_2026 -> Approved_2026 on disk
    new_dir = root_path / "Approved_2026"
    shutil.move(str(old_dir), str(new_dir))

    reconciler = IncrementalReconciler(root_repo, file_repo)
    event = DebouncedEvent(
        event_type="moved",
        src_path=str(old_dir),
        dest_path=str(new_dir),
        is_directory=True,
    )
    reconciler.process_event(event)

    # Search for files: they must still exist, but with updated paths!
    results = search_service.search("INV-DRAFT-01")
    assert len(results) == 1
    assert "Approved_2026" in results[0].relative_path
    assert "Drafts_2026" not in results[0].relative_path
    assert os.path.exists(results[0].absolute_path)


def test_directory_deletion_removes_nested_files(root_repo, file_repo, scan_repo, temp_dir: Path):
    root_path = temp_dir / "DeleteRoot"
    del_dir = root_path / "Temporary_Batch"
    del_dir.mkdir(parents=True)

    (del_dir / "INV-TEMP-01.pdf").write_text("t1")
    (del_dir / "INV-TEMP-02.xlsx").write_text("t2")

    root_service = RootManagementService(root_repo)
    root = root_service.add_root(str(root_path))

    indexing_service = IndexingService(root_repo, file_repo, scan_repo)
    indexing_service.scan_root(root.id)

    search_service = SearchService(file_repo)
    assert search_service.get_total_indexed() == 2

    # Delete folder
    shutil.rmtree(str(del_dir))

    reconciler = IncrementalReconciler(root_repo, file_repo)
    event = DebouncedEvent(
        event_type="deleted",
        src_path=str(del_dir),
        is_directory=True,
    )
    reconciler.process_event(event)

    assert search_service.get_total_indexed() == 0
    assert len(search_service.search("INV-TEMP-01")) == 0
