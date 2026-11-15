import os
from pathlib import Path

import pytest

from app.application.indexing_service import IndexingService
from app.domain.enums import ScanStatus
from app.domain.exceptions import ScanInterruptedError
from app.domain.models import IndexedFile, RootDirectory
from app.infrastructure.synchronization.event_processor import DebouncedEvent
from app.infrastructure.synchronization.reconciliation import IncrementalReconciler


def test_incremental_reconciliation_create_and_delete(root_repo, file_repo, temp_dir: Path):
    root_path = temp_dir / "LiveRoot"
    root_path.mkdir()

    root_id = root_repo.add_root(
        RootDirectory(
            id=None,
            absolute_path=str(root_path),
            display_name="Live Root",
        )
    )

    reconciler = IncrementalReconciler(root_repo, file_repo)

    # 1. Simulate new invoice file created on disk
    new_file = root_path / "INV-NEW-99.pdf"
    new_file.write_text("invoice binary data")

    event = DebouncedEvent(event_type="created", src_path=str(new_file))
    reconciler.process_event(event)

    assert file_repo.get_total_indexed_count() == 1
    record = file_repo.get_file_by_path(root_id, "INV-NEW-99.pdf")
    assert record is not None
    assert record.filename == "INV-NEW-99.pdf"

    # 2. Simulate file deleted on disk
    event_del = DebouncedEvent(event_type="deleted", src_path=str(new_file))
    reconciler.process_event(event_del)

    assert file_repo.get_total_indexed_count() == 0
    assert file_repo.get_file_by_path(root_id, "INV-NEW-99.pdf") is None


def test_interrupted_scan_preserves_existing_records(root_repo, file_repo, scan_repo, temp_dir: Path):
    root_path = temp_dir / "InterruptedRoot"
    sub_dir = root_path / "existing"
    sub_dir.mkdir(parents=True)

    root_id = root_repo.add_root(
        RootDirectory(
            id=None,
            absolute_path=str(root_path),
            display_name="Interrupted Root",
        )
    )

    # Pre-populate database with an existing invoice
    existing_file = IndexedFile(
        id=None,
        root_id=root_id,
        filename="EXISTING-INV-001.pdf",
        normalized_filename="existing-inv-001.pdf",
        normalized_stem="existing-inv-001",
        extension=".pdf",
        relative_path="existing\\EXISTING-INV-001.pdf",
        last_seen_scan_id=1,
    )
    file_repo.batch_upsert([existing_file])
    assert file_repo.get_total_indexed_count() == 1

    service = IndexingService(root_repo, file_repo, scan_repo)

    # Start a scan but immediately cancel it
    service._cancel_event.set()
    with pytest.raises(ScanInterruptedError):
        service.scan_root(root_id)

    # Verify existing file was NOT deleted because the scan was interrupted
    assert file_repo.get_total_indexed_count() == 1
    preserved = file_repo.get_file_by_path(root_id, "existing\\EXISTING-INV-001.pdf")
    assert preserved is not None
