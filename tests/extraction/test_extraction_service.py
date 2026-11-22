from pathlib import Path
import openpyxl
import pytest

from app.application.extraction_service import ExtractionService
from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.application.search_service import SearchService
from app.domain.enums import ConflictStrategy, ExtractionStatus
from app.infrastructure.database.connection import DatabaseConnectionManager, DatabaseWriter
from app.infrastructure.database.repositories import (
    SqliteFileRepository,
    SqliteRootRepository,
    SqliteScanRunRepository,
)


@pytest.fixture
def extraction_env(tmp_path):
    # Setup test DB
    db_path = tmp_path / "test_extraction.db"
    conn_mgr = DatabaseConnectionManager(db_path)
    writer = DatabaseWriter(conn_mgr)
    writer.start()

    root_repo = SqliteRootRepository(conn_mgr, writer)
    scan_repo = SqliteScanRunRepository(conn_mgr, writer)
    file_repo = SqliteFileRepository(conn_mgr, writer)

    root_svc = RootManagementService(root_repo)
    idx_svc = IndexingService(root_repo, file_repo, scan_repo)
    search_svc = SearchService(file_repo)
    extraction_svc = ExtractionService(search_svc)

    # Setup source directory with mock files
    source_root = tmp_path / "source_invoices"
    source_root.mkdir()

    # 1. Exact match PDF & XLSX
    (source_root / "INV-2026-001.pdf").write_bytes(b"%PDF-test-001")
    (source_root / "INV-2026-001.xlsx").write_bytes(b"PK-excel-test-001")

    # 2. PDF only
    (source_root / "INV-2026-002.pdf").write_bytes(b"%PDF-test-002")

    # 3. Partial / prefix match
    (source_root / "ACME_PO_9950.pdf").write_bytes(b"%PDF-po-9950")

    # Register root and index
    root_entity = root_svc.add_root(str(source_root))
    scan_run = idx_svc.scan_root(root_entity.id)
    assert scan_run.files_discovered == 4

    yield {
        "extraction_svc": extraction_svc,
        "search_svc": search_svc,
        "source_root": source_root,
        "tmp_path": tmp_path,
    }

    writer.stop()


def test_extraction_service_full_pipeline(extraction_env):
    env = extraction_env
    svc: ExtractionService = env["extraction_svc"]
    tmp_path: Path = env["tmp_path"]

    # Create target folder
    target_dir = tmp_path / "destination_folder"
    target_dir.mkdir()

    # Create input manifest
    manifest_path = tmp_path / "test_manifest.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Invoice Name", "File Type", "Match Mode", "Priority", "Department"])
    # Row 1: Requests both PDF and XLSX
    ws.append(["INV-2026-001", "pdf,xlsx", "exact", "all", "Finance"])
    # Row 2: Requests PDF only for INV-2026-001 (should skip xlsx)
    ws.append(["INV-2026-001", "pdf", "exact", "all", "Audit"])
    # Row 3: Single PDF
    ws.append(["INV-2026-002", "", "exact", "all", "Procurement"])
    # Row 4: Partial prefix match
    ws.append(["ACME_PO", "", "prefix", "all", "Operations"])
    # Row 5: Missing invoice
    ws.append(["INV-99999-NOTFOUND", "", "exact", "all", "Tax"])
    wb.save(manifest_path)
    wb.close()

    # Execute extraction
    job_result = svc.execute_extraction(
        input_excel_path=str(manifest_path),
        target_folder=str(target_dir),
        conflict_strategy=ConflictStrategy.RENAME,
    )

    assert job_result.total_rows == 5
    assert job_result.rows_found >= 3
    assert job_result.rows_not_found == 1
    assert job_result.total_files_copied >= 4
    assert Path(job_result.output_excel_path).exists()

    # Verify target directory has copied files
    copied_files = [f.name for f in target_dir.iterdir() if f.is_file()]
    assert any("INV-2026-001.pdf" in f for f in copied_files)
    assert any("INV-2026-001.xlsx" in f for f in copied_files)
    assert any("INV-2026-002.pdf" in f for f in copied_files)
    assert any("ACME_PO_9950.pdf" in f for f in copied_files)

    # Verify output Excel report
    out_wb = openpyxl.load_workbook(job_result.output_excel_path)
    assert "Extraction Summary" in out_wb.sheetnames

    # Check data sheet has audit columns
    data_sheet = out_wb.worksheets[1]
    # Header check
    headers = [cell.value for cell in data_sheet[1]]
    assert "Extraction Status" in headers
    assert "Files Copied" in headers
    assert "Copied Filenames" in headers
    assert "Copied File Types" in headers
    assert "Match Type" in headers
    assert "Skipped Files" in headers

    # Verify Row 5 (Missing invoice)
    # Row 5 is at row_idx 6 in openpyxl
    status_col_idx = headers.index("Extraction Status") + 1
    r5_status = data_sheet.cell(row=6, column=status_col_idx).value
    assert r5_status == ExtractionStatus.NOT_FOUND.value

    out_wb.close()
