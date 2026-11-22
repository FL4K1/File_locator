import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import openpyxl

from app.domain.enums import SearchMode, SupportedExtension
from app.domain.models import ExtractionRequest
from app.infrastructure.logging.logger import get_logger

logger = get_logger("excel_parser")

COLUMN_ALIASES: Dict[str, str] = {
    # Invoice Name aliases
    "invoice name": "invoice_name",
    "invoice_name": "invoice_name",
    "invoicename": "invoice_name",
    "invoice": "invoice_name",
    "file name": "invoice_name",
    "filename": "invoice_name",
    "file_name": "invoice_name",
    "name": "invoice_name",
    "invoice number": "invoice_name",
    "invoice_number": "invoice_name",
    "invoicenumber": "invoice_name",
    "invoice no": "invoice_name",
    "invoice no.": "invoice_name",
    "invoice_no": "invoice_name",
    "invoice id": "invoice_name",
    "invoice_id": "invoice_name",
    # File Type aliases
    "file type": "file_type",
    "file_type": "file_type",
    "filetype": "file_type",
    "type": "file_type",
    "format": "file_type",
    "extension": "file_type",
    "ext": "file_type",
    "file extension": "file_type",
    "file_extension": "file_type",
    # Match Mode aliases
    "match mode": "match_mode",
    "match_mode": "match_mode",
    "matchmode": "match_mode",
    "match type": "match_mode",
    "search mode": "match_mode",
    "search type": "match_mode",
    "mode": "match_mode",
    # Priority aliases
    "priority": "priority",
    "preference": "priority",
    "prefer": "priority",
}


class ExcelManifestParser:
    """
    Parses an Excel (.xlsx) manifest into ExtractionRequest domain models.
    """

    def __init__(self, file_path: str, header_row: int = 1):
        self.file_path = str(Path(file_path).resolve())
        self.header_row = header_row

    def validate_structure(self) -> Tuple[bool, str]:
        """
        Pre-flight validation: verifies file exists and contains the required 'Invoice Name' column.
        """
        if not os.path.exists(self.file_path):
            return False, f"File does not exist: {self.file_path}"

        if not self.file_path.lower().endswith(".xlsx"):
            return False, "Only Excel .xlsx workbooks are supported."

        try:
            wb = openpyxl.load_workbook(self.file_path, read_only=True, data_only=True)
            sheet = wb.active
            if not sheet:
                wb.close()
                return False, "Workbook has no active sheets."

            # Read header row
            header_cells = next(sheet.iter_rows(min_row=self.header_row, max_row=self.header_row, values_only=True), None)
            wb.close()

            if not header_cells:
                return False, f"Header row {self.header_row} is empty."

            col_map = self._map_headers(header_cells)
            if "invoice_name" not in col_map.values():
                recognized = [str(c) for c in header_cells if c is not None]
                return (
                    False,
                    f"Required column 'Invoice Name' (or alias) not found. Present headers: {', '.join(recognized)}",
                )

            return True, "Valid manifest structure."
        except Exception as e:
            logger.error(f"Failed to validate Excel structure: {e}", exc_info=True)
            return False, f"Error reading Excel file: {e}"

    def parse(self) -> Tuple[List[ExtractionRequest], List[str]]:
        """
        Parses the manifest rows into ExtractionRequests.
        Returns (requests, warnings).
        """
        valid, msg = self.validate_structure()
        if not valid:
            raise ValueError(msg)

        requests: List[ExtractionRequest] = []
        warnings: List[str] = []

        wb = openpyxl.load_workbook(self.file_path, read_only=True, data_only=True)
        try:
            sheet = wb.active
            assert sheet is not None

            # Read headers
            rows_iter = sheet.iter_rows(min_row=self.header_row, values_only=True)
            raw_headers = next(rows_iter, None)
            if not raw_headers:
                return [], ["Empty workbook or header row."]

            headers = [str(h).strip() if h is not None else f"Column_{i+1}" for i, h in enumerate(raw_headers)]
            col_mapping = self._map_headers(headers)

            # Invert: canonical_name -> list of column indices
            canonical_indices: Dict[str, int] = {}
            for idx, canonical in col_mapping.items():
                if canonical not in canonical_indices:
                    canonical_indices[canonical] = idx

            inv_name_idx = canonical_indices["invoice_name"]
            file_type_idx = canonical_indices.get("file_type")
            match_mode_idx = canonical_indices.get("match_mode")
            priority_idx = canonical_indices.get("priority")

            current_row_num = self.header_row
            for row_values in rows_iter:
                current_row_num += 1
                if not row_values or all(v is None or str(v).strip() == "" for v in row_values):
                    # Purely blank row
                    continue

                # Extract invoice name
                raw_inv_name = row_values[inv_name_idx] if inv_name_idx < len(row_values) else None
                if raw_inv_name is None or str(raw_inv_name).strip() == "":
                    warnings.append(f"Row {current_row_num}: Missing invoice name, skipped.")
                    continue

                inv_name_str = str(raw_inv_name).strip()

                # Preserve all original row columns
                orig_data: Dict[str, Any] = {}
                for idx, h_name in enumerate(headers):
                    val = row_values[idx] if idx < len(row_values) else None
                    orig_data[h_name] = val

                # Parse file type
                raw_file_type = (
                    str(row_values[file_type_idx]).strip()
                    if file_type_idx is not None and file_type_idx < len(row_values) and row_values[file_type_idx] is not None
                    else ""
                )
                type_filter = self._parse_file_type_filter(raw_file_type)

                # Check if invoice name has extension (e.g. INV-100.pdf)
                stem, ext = os.path.splitext(inv_name_str)
                if ext.lower() in SupportedExtension.all_extensions():
                    if not type_filter:
                        type_filter = {ext.lower()}

                # Parse match mode
                raw_mode = (
                    str(row_values[match_mode_idx]).strip()
                    if match_mode_idx is not None and match_mode_idx < len(row_values) and row_values[match_mode_idx] is not None
                    else ""
                )
                mode = self._parse_match_mode(raw_mode)

                # Parse priority
                raw_priority = (
                    str(row_values[priority_idx]).strip().lower()
                    if priority_idx is not None and priority_idx < len(row_values) and row_values[priority_idx] is not None
                    else "all"
                )
                if raw_priority not in {"all", "first", "newest", "largest"}:
                    raw_priority = "all"

                req = ExtractionRequest(
                    row_index=current_row_num,
                    invoice_name=inv_name_str,
                    file_type_filter=type_filter,
                    match_mode=mode,
                    priority=raw_priority,
                    original_row_data=orig_data,
                )
                requests.append(req)

            return requests, warnings
        finally:
            wb.close()

    @staticmethod
    def _map_headers(headers: Tuple[Any, ...] | List[Any]) -> Dict[int, str]:
        """Maps column index to canonical column name."""
        col_mapping: Dict[int, str] = {}
        for idx, h in enumerate(headers):
            if h is None:
                continue
            normalized = str(h).strip().lower()
            if normalized in COLUMN_ALIASES:
                col_mapping[idx] = COLUMN_ALIASES[normalized]
        return col_mapping

    @staticmethod
    def _parse_file_type_filter(raw_value: str) -> Optional[Set[str]]:
        if not raw_value:
            return None
        raw_clean = raw_value.strip().lower()
        if raw_clean in {"all", "*", "any"}:
            return None

        parts = [p.strip() for p in raw_clean.replace(";", ",").split(",") if p.strip()]
        result: Set[str] = set()
        for p in parts:
            if not p.startswith("."):
                p = "." + p
            result.add(p)
        return result if result else None

    @staticmethod
    def _parse_match_mode(raw_value: str) -> SearchMode:
        if not raw_value:
            return SearchMode.ALL

        val = raw_value.strip().lower()
        if val in {"exact", "exact_match", "strict"}:
            return SearchMode.EXACT
        elif val in {"prefix", "starts_with", "startswith"}:
            return SearchMode.PREFIX
        elif val in {"contains", "substring", "partial"}:
            return SearchMode.CONTAINS
        return SearchMode.ALL
