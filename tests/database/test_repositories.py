import pytest

from app.domain.enums import FileStatus
from app.domain.models import IndexedFile, RootDirectory, ScanRun, SearchQuery


def test_root_repository_crud(root_repo):
    root = RootDirectory(
        id=None,
        absolute_path="C:\\CompanyInvoices",
        display_name="Company Invoices",
    )
    root_id = root_repo.add_root(root)
    assert root_id > 0

    fetched = root_repo.get_root(root_id)
    assert fetched is not None
    assert fetched.absolute_path == "C:\\CompanyInvoices"
    assert fetched.display_name == "Company Invoices"
    assert fetched.enabled is True

    # Update
    fetched.display_name = "Updated Invoices"
    root_repo.update_root(fetched)
    updated = root_repo.get_root(root_id)
    assert updated.display_name == "Updated Invoices"

    # Delete
    root_repo.delete_root(root_id)
    assert root_repo.get_root(root_id) is None


def test_file_repository_unique_constraint(root_repo, file_repo):
    root_id = root_repo.add_root(
        RootDirectory(
            id=None,
            absolute_path="C:\\Invoices",
            display_name="Invoices",
        )
    )

    f1 = IndexedFile(
        id=None,
        root_id=root_id,
        filename="INV-100.pdf",
        normalized_filename="inv-100.pdf",
        normalized_stem="inv-100",
        extension=".pdf",
        relative_path="2026\\INV-100.pdf",
        file_size=1024,
    )
    ins, _ = file_repo.batch_upsert([f1])
    assert file_repo.get_total_indexed_count() == 1

    # Re-inserting with updated size should upsert (not duplicate)
    f1_updated = IndexedFile(
        id=None,
        root_id=root_id,
        filename="INV-100.pdf",
        normalized_filename="inv-100.pdf",
        normalized_stem="inv-100",
        extension=".pdf",
        relative_path="2026\\INV-100.pdf",
        file_size=2048,
    )
    file_repo.batch_upsert([f1_updated])
    assert file_repo.get_total_indexed_count() == 1

    fetched = file_repo.get_file_by_path(root_id, "2026\\INV-100.pdf")
    assert fetched is not None
    assert fetched.file_size == 2048


def test_scan_run_lifecycle(root_repo, scan_repo):
    root_id = root_repo.add_root(
        RootDirectory(
            id=None,
            absolute_path="C:\\Invoices",
            display_name="Invoices",
        )
    )

    scan_id = scan_repo.create_scan_run(root_id)
    assert scan_id > 0

    scan_run = scan_repo.get_scan_run(scan_id)
    assert scan_run is not None
    assert scan_run.status == "RUNNING"

    scan_run.status = "COMPLETED"
    scan_run.files_discovered = 150
    scan_run.files_inserted = 150
    scan_repo.update_scan_run(scan_run)

    latest = scan_repo.get_latest_scan_for_root(root_id)
    assert latest is not None
    assert latest.status == "COMPLETED"
    assert latest.files_discovered == 150
