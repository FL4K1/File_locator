from pathlib import Path
import openpyxl
import pytest

from app.domain.enums import SearchMode
from app.infrastructure.excel.excel_parser import ExcelManifestParser


def create_test_manifest(file_path: Path, headers: list, rows: list) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    wb.save(file_path)
    wb.close()
    return file_path


def test_excel_parser_standard_headers(tmp_path):
    excel_path = tmp_path / "manifest.xlsx"
    headers = ["Invoice Name", "File Type", "Match Mode", "Priority", "Customer Notes"]
    rows = [
        ["INV-2026-001", "pdf", "exact", "first", "Urgent client invoice"],
        ["INV-2026-002", "pdf,xlsx", "all", "all", "Audit batch"],
        ["INV-2026-003.pdf", "", "", "", "Explicit extension in name"],
        ["", "pdf", "exact", "all", "Blank name should be skipped"],
    ]
    create_test_manifest(excel_path, headers, rows)

    parser = ExcelManifestParser(str(excel_path))
    valid, msg = parser.validate_structure()
    assert valid is True

    requests, warnings = parser.parse()
    assert len(requests) == 3
    assert len(warnings) == 1  # 1 warning for empty invoice name

    # Row 1
    assert requests[0].invoice_name == "INV-2026-001"
    assert requests[0].file_type_filter == {".pdf"}
    assert requests[0].match_mode == SearchMode.EXACT
    assert requests[0].priority == "first"
    assert requests[0].original_row_data["Customer Notes"] == "Urgent client invoice"

    # Row 2
    assert requests[1].invoice_name == "INV-2026-002"
    assert requests[1].file_type_filter == {".pdf", ".xlsx"}
    assert requests[1].match_mode == SearchMode.ALL
    assert requests[1].priority == "all"

    # Row 3 (Extension in filename auto-inferred)
    assert requests[2].invoice_name == "INV-2026-003.pdf"
    assert requests[2].file_type_filter == {".pdf"}


def test_excel_parser_column_aliases(tmp_path):
    excel_path = tmp_path / "aliases_manifest.xlsx"
    # Using alias names
    headers = ["Invoice Number", "Format", "Search Type", "Preference"]
    rows = [
        ["PO-99881", "xlsx", "prefix", "newest"],
    ]
    create_test_manifest(excel_path, headers, rows)

    parser = ExcelManifestParser(str(excel_path))
    valid, _ = parser.validate_structure()
    assert valid is True

    requests, _ = parser.parse()
    assert len(requests) == 1
    assert requests[0].invoice_name == "PO-99881"
    assert requests[0].file_type_filter == {".xlsx"}
    assert requests[0].match_mode == SearchMode.PREFIX
    assert requests[0].priority == "newest"


def test_excel_parser_missing_invoice_name_column(tmp_path):
    excel_path = tmp_path / "invalid_manifest.xlsx"
    headers = ["Amount", "Vendor", "Date"]
    rows = [["$100", "Acme", "2026-01-01"]]
    create_test_manifest(excel_path, headers, rows)

    parser = ExcelManifestParser(str(excel_path))
    valid, msg = parser.validate_structure()
    assert valid is False
    assert "Required column 'Invoice Name'" in msg

    with pytest.raises(ValueError):
        parser.parse()
