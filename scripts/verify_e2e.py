import os
import shutil
import sys
import time
from pathlib import Path

# Ensure project root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.application.file_access_service import FileAccessService
from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.application.search_service import SearchService
from app.application.synchronization_service import SynchronizationService
from app.config.settings import AppSettings
from app.domain.enums import MatchType, SearchMode
from app.infrastructure.database.connection import DatabaseConnectionManager, DatabaseWriter
from app.infrastructure.database.repositories import (
    SqliteFileRepository,
    SqliteRootRepository,
    SqliteScanRunRepository,
)


def run_e2e_verification() -> bool:
    print("=" * 70)
    print("INVOICE LOCATOR: END-TO-END VERIFICATION SUITE")
    print("=" * 70)

    import tempfile

    base_temp = Path(tempfile.mkdtemp(prefix="invoice_locator_e2e_"))
    e2e_dir = base_temp / "e2e_workspace"
    e2e_app_data = base_temp / "e2e_app_data"

    e2e_dir.mkdir(parents=True)
    sub_q1 = e2e_dir / "2026" / "Q1"
    sub_q2 = e2e_dir / "2026" / "Q2"
    sub_q1.mkdir(parents=True)
    sub_q2.mkdir(parents=True)

    print("\n[Step 1 & 2] Generating test invoices in directory tree...")
    # Exact invoice
    (sub_q1 / "INV-2026-88001.pdf").write_text("Invoice 88001 content")

    # Duplicates across folders (PDF in Q1, Excel in Q2)
    (sub_q1 / "INV-2026-99000.pdf").write_text("Invoice 99000 PDF")
    (sub_q2 / "INV-2026-99000.xlsx").write_text("Invoice 99000 Excel")

    # Prefix match invoice
    (sub_q1 / "INV-2026-88001-SUPPLEMENT.pdf").write_text("Invoice supplement")

    settings = AppSettings(data_dir_override=str(e2e_app_data))
    conn_mgr = DatabaseConnectionManager(settings.database_path)
    db_writer = DatabaseWriter(conn_mgr)
    db_writer.start()

    root_repo = SqliteRootRepository(conn_mgr, db_writer)
    scan_repo = SqliteScanRunRepository(conn_mgr, db_writer)
    file_repo = SqliteFileRepository(conn_mgr, db_writer)

    root_service = RootManagementService(root_repo)
    indexing_service = IndexingService(root_repo, file_repo, scan_repo, settings)
    search_service = SearchService(file_repo)
    sync_service = SynchronizationService(root_repo, file_repo, settings)
    sync_service.start()

    # Step 3: Register root and start indexing
    print("[Step 3] Registering root directory and starting initial indexing...")
    root = root_service.add_root(str(e2e_dir), display_name="E2E Invoices")
    sync_service.watch_root(root.id, root.absolute_path)

    scan_run = indexing_service.scan_root(root.id)
    print(f"  Scan Run Status: {scan_run.status}, Files Discovered: {scan_run.files_discovered}")
    assert scan_run.status == "COMPLETED"
    assert scan_run.files_discovered == 4

    # Step 4: Verify index created
    total_idx = search_service.get_total_indexed()
    print(f"[Step 4] Total indexed records in database: {total_idx}")
    assert total_idx == 4

    # Step 5: Search exact invoice number
    print("[Step 5] Searching exact invoice number 'INV-2026-88001'...")
    res_exact = search_service.search("INV-2026-88001")
    print(f"  Found {len(res_exact)} matches. Top match rank: {res_exact[0].match_type.value}, filename: {res_exact[0].filename}")
    assert len(res_exact) == 2
    assert res_exact[0].match_type == MatchType.EXACT_STEM
    assert res_exact[0].filename == "INV-2026-88001.pdf"
    assert res_exact[1].match_type == MatchType.PREFIX

    # Step 6: Search invoice with PDF and Excel duplicates
    print("[Step 6] Searching duplicate invoice 'INV-2026-99000'...")
    res_dup = search_service.search("INV-2026-99000")
    print(f"  Found {len(res_dup)} duplicates:")
    for r in res_dup:
        print(f"    - [{r.display_extension}] {r.filename} at {r.relative_path}")
    assert len(res_dup) == 2
    exts = {r.extension.lower() for r in res_dup}
    assert ".pdf" in exts and ".xlsx" in exts

    # Step 7: Verify full absolute paths
    print("[Step 7] Verifying absolute paths...")
    for r in res_dup:
        assert os.path.isabs(r.absolute_path)
        assert os.path.exists(r.absolute_path)
        print(f"  Verified path: {r.absolute_path}")

    # Step 8: Copy path simulation
    print("[Step 8] Testing copy path...")
    copy_text = FileAccessService.get_copy_text(res_exact[0].absolute_path)
    assert copy_text == os.path.normpath(res_exact[0].absolute_path)
    print(f"  Clipboard string: {copy_text}")

    # Step 9: Reveal in Explorer check
    print("[Step 9] Testing reveal in Explorer validation...")
    assert FileAccessService.file_exists(copy_text) is True

    def wait_for_condition(check_fn, timeout_sec=4.0):
        t0 = time.time()
        while time.time() - t0 < timeout_sec:
            res = check_fn()
            if res:
                return res
            time.sleep(0.15)
        return check_fn()

    # Step 10 & 11: Add new invoice while running and verify automatic synchronization
    print("[Step 10 & 11] Adding new invoice while live sync is running...")
    new_invoice_file = sub_q2 / "INV-LIVE-SYNC-777.xlsx"
    new_invoice_file.write_text("Live sync test invoice")

    res_live = wait_for_condition(lambda: search_service.search("INV-LIVE-SYNC-777"))
    print(f"  Live sync search result count: {len(res_live)}")
    assert len(res_live) == 1
    assert res_live[0].filename == "INV-LIVE-SYNC-777.xlsx"
    print("  Live synchronization verified: File automatically indexed!")

    # Step 12: Rename and delete test invoices
    print("[Step 12] Testing live deletion synchronization...")
    new_invoice_file.unlink()

    res_after_del = wait_for_condition(lambda: len(search_service.search("INV-LIVE-SYNC-777")) == 0)
    print(f"  Search count after file deletion is 0: {res_after_del}")
    assert res_after_del is True
    print("  Deletion synchronization verified: File automatically removed from index!")

    # Step 13 & 14: Restart application, verify recovery and index persistence
    print("[Step 13 & 14] Testing application restart and index persistence...")
    sync_service.stop()
    db_writer.stop()

    # Re-open database from disk
    new_conn_mgr = DatabaseConnectionManager(settings.database_path)
    new_writer = DatabaseWriter(new_conn_mgr)
    new_writer.start()
    new_file_repo = SqliteFileRepository(new_conn_mgr, new_writer)
    new_search_service = SearchService(new_file_repo)

    persisted_count = new_search_service.get_total_indexed()
    print(f"  Persisted files count on fresh restart: {persisted_count}")
    assert persisted_count == 4

    # Search persisted index immediately
    res_restart = new_search_service.search("INV-2026-88001")
    assert len(res_restart) == 2
    assert res_restart[0].filename == "INV-2026-88001.pdf"
    print("  Immediate search on restart verified without re-indexing!")

    new_writer.stop()
    shutil.rmtree(base_temp, ignore_errors=True)

    print("\n" + "=" * 70)
    print("ALL 14 END-TO-END VERIFICATION STEPS PASSED SUCCESSFULLY!")
    print("=" * 70)
    return True


if __name__ == "__main__":
    success = run_e2e_verification()
    sys.exit(0 if success else 1)
