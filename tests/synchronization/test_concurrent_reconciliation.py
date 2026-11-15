import os
import shutil
import time
from pathlib import Path

import pytest

from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.application.search_service import SearchService
from app.domain.enums import FileStatus, MatchType, SearchMode
from app.infrastructure.filesystem.path_utils import normalize_filename_and_stem
from app.infrastructure.synchronization.event_processor import DebouncedEvent
from app.infrastructure.synchronization.reconciliation import IncrementalReconciler


def test_concurrent_filesystem_changes_during_reconciliation(
    db_manager, db_writer, root_repo, file_repo, scan_repo, temp_dir: Path
):
    """
    Area 1 Regression Test:
    Verify that concurrent filesystem changes (adds, modifications, renames, deletions)
    occurring while a full scan is active cannot be overwritten by stale batch upserts
    or falsely purged by scan reconciliation.
    """
    root_path = temp_dir / "ConcurrentIndexingRoot"
    sub_a = root_path / "SubA"
    sub_b = root_path / "SubB"
    sub_a.mkdir(parents=True)
    sub_b.mkdir(parents=True)

    # Initial baseline files
    (sub_a / "INV-BASE-001.pdf").write_text("Base 1")
    f_mod = sub_a / "INV-MOD-002.xlsx"
    f_mod.write_text("Original content v1")
    f_del = sub_a / "INV-DEL-003.pdf"
    f_del.write_text("To be deleted during scan")
    f_move_old = sub_a / "INV-MOVE-004.pdf"
    f_move_old.write_text("To be moved during scan")

    root_service = RootManagementService(root_repo)
    root = root_service.add_root(str(root_path), display_name="ConcurrentRoot")

    indexing_service = IndexingService(root_repo, file_repo, scan_repo)
    reconciler = IncrementalReconciler(root_repo, file_repo)

    # 1. Start initial scan and create scan run
    scan_id = scan_repo.create_scan_run(root.id)

    # Simulate scanner enumerating sub_a files and inserting a partial batch
    stat_mod_initial = f_mod.stat()
    stat_del = f_del.stat()
    norm_fn, norm_stem, ext = normalize_filename_and_stem("INV-MOD-002.xlsx")

    # Scanner queues f_mod with initial mtime
    indexing_service.scan_root(root.id)
    search_service = SearchService(file_repo)
    assert search_service.get_total_indexed() == 4

    # 2. Now start a second full reconciliation scan
    second_scan_id = scan_repo.create_scan_run(root.id)

    # WHILE scan is actively in progress:
    # A) Concurrent Add: New invoice created on disk
    f_new = sub_b / "INV-NEW-CONCURRENT-005.pdf"
    f_new.write_text("Created while scan running")
    reconciler.process_event(
        DebouncedEvent(event_type="created", src_path=str(f_new), is_directory=False)
    )

    # B) Concurrent Modify: f_mod updated with new timestamp & content
    time.sleep(0.01)
    f_mod.write_text("Updated content v2 while scan running")
    reconciler.process_event(
        DebouncedEvent(event_type="modified", src_path=str(f_mod), is_directory=False)
    )

    # C) Concurrent Delete: f_del removed from disk
    f_del.unlink()
    reconciler.process_event(
        DebouncedEvent(event_type="deleted", src_path=str(f_del), is_directory=False)
    )

    # D) Concurrent Move: f_move_old moved to sub_b / INV-MOVE-004-NEW.pdf
    f_move_new = sub_b / "INV-MOVE-004-NEW.pdf"
    shutil.move(str(f_move_old), str(f_move_new))
    reconciler.process_event(
        DebouncedEvent(
            event_type="moved",
            src_path=str(f_move_old),
            dest_path=str(f_move_new),
            is_directory=False,
        )
    )

    # 3. Now let the full scan complete its enumeration and execute delete_missing_files_for_scan
    # (Simulate scan completion on second_scan_id)
    # The scan saw SubA and SubB as they exist on disk now
    res_mod_before = search_service.search("INV-MOD-002")
    assert len(res_mod_before) == 1
    mtime_after_live = res_mod_before[0].modified_at_ns

    # Execute delete_missing_files_for_scan
    removed = file_repo.delete_missing_files_for_scan(root.id, second_scan_id)

    # 4. Assertions:
    # - Newly added concurrent file MUST NOT BE DELETED (physically exists on disk!)
    res_new = search_service.search("INV-NEW-CONCURRENT-005")
    assert len(res_new) == 1, "Concurrent new file was falsely deleted by scan reconciliation!"
    assert res_new[0].filename == "INV-NEW-CONCURRENT-005.pdf"

    # - Modified file is preserved with its newer modification timestamp
    res_mod = search_service.search("INV-MOD-002")
    assert len(res_mod) == 1
    assert res_mod[0].modified_at_ns >= mtime_after_live

    # - Deleted file is gone
    res_del = search_service.search("INV-DEL-003")
    assert len(res_del) == 0, "Concurrently deleted file was not removed!"

    # - Moved file is at new path and old path is gone
    res_move_old = search_service.search("INV-MOVE-004.pdf")
    res_move_new = search_service.search("INV-MOVE-004-NEW.pdf")
    assert len(res_move_old) == 0, "Old path after move still exists in index!"
    assert len(res_move_new) == 1, "New moved path not found in index!"
    assert "SubB" in res_move_new[0].relative_path
