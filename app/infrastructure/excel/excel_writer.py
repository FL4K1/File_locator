import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.domain.enums import ExtractionStatus
from app.domain.models import ExtractionJobResult, ExtractionRowResult
from app.infrastructure.logging.logger import get_logger

logger = get_logger("excel_writer")

RESULT_COLUMNS = [
    "Extraction Status",
    "Files Copied",
    "Copied Filenames",
    "Copied File Types",
    "Match Type",
    "Total Matches Found",
    "Skipped Files",
    "Source Paths",
    "Target Paths",
    "Errors",
    "Extraction Timestamp",
]

# Color Fills (Professional Pastel Shades)
FILL_HEADER = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
FONT_HEADER = Font(name="Segoe UI", size=10, bold=True, color="F8FAFC")

FILL_SUCCESS = PatternFill(start_color="D1E7DD", end_color="D1E7DD", fill_type="solid")
FONT_SUCCESS = Font(name="Segoe UI", size=9, bold=True, color="0F5132")

FILL_WARNING = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")
FONT_WARNING = Font(name="Segoe UI", size=9, bold=True, color="664D03")

FILL_ERROR = PatternFill(start_color="F8D7DA", end_color="F8D7DA", fill_type="solid")
FONT_ERROR = Font(name="Segoe UI", size=9, bold=True, color="842029")

FONT_DATA = Font(name="Segoe UI", size=9, color="1E293B")
ALIGN_CENTER = Alignment(horizontal="center", vertical="center")
ALIGN_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)

THIN_BORDER = Border(
    left=Side(style="thin", color="E2E8F0"),
    right=Side(style="thin", color="E2E8F0"),
    top=Side(style="thin", color="E2E8F0"),
    bottom=Side(style="thin", color="E2E8F0"),
)


class ExcelResultWriter:
    """
    Writes batch extraction results into a new Excel workbook by appending
    audit columns to the original data and attaching an executive summary sheet.
    """

    def __init__(self, input_excel_path: str, output_excel_path: Optional[str] = None, header_row: int = 1):
        self.input_excel_path = str(Path(input_excel_path).resolve())
        self.header_row = header_row

        if output_excel_path:
            self.output_excel_path = str(Path(output_excel_path).resolve())
        else:
            p = Path(self.input_excel_path)
            ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
            self.output_excel_path = str(p.parent / f"{p.stem}_EXTRACTED_{ts}{p.suffix}")

    def write_results(
        self,
        row_results: List[ExtractionRowResult],
        job_result: ExtractionJobResult,
    ) -> str:
        """
        Loads the original workbook, appends result columns to the active sheet,
        attaches a summary sheet, and saves to the output path.
        """
        wb = openpyxl.load_workbook(self.input_excel_path)
        try:
            sheet = wb.active
            assert sheet is not None

            # Determine starting column for results
            max_col = sheet.max_column
            # Check if last column has any data in header row
            start_col = max_col + 1
            # If the user has empty columns at the end, find actual last header column
            for col in range(max_col, 0, -1):
                cell_val = sheet.cell(row=self.header_row, column=col).value
                if cell_val is not None and str(cell_val).strip() != "":
                    start_col = col + 1
                    break

            # 1. Write Header Row for Result Columns
            for i, col_title in enumerate(RESULT_COLUMNS):
                col_idx = start_col + i
                cell = sheet.cell(row=self.header_row, column=col_idx, value=col_title)
                cell.fill = FILL_HEADER
                cell.font = FONT_HEADER
                cell.alignment = ALIGN_CENTER
                cell.border = THIN_BORDER

            # Index results by row_index
            results_by_row = {r.row_index: r for r in row_results}

            # 2. Write Data Rows
            max_row = sheet.max_row
            for row_idx in range(self.header_row + 1, max_row + 1):
                res = results_by_row.get(row_idx)
                if not res:
                    continue

                row_values = [
                    res.status,
                    res.files_copied,
                    "; ".join(res.copied_filenames) if res.copied_filenames else "-",
                    "; ".join(res.copied_file_types) if res.copied_file_types else "-",
                    "; ".join(res.match_types) if res.match_types else "-",
                    res.total_matches_found,
                    "; ".join(res.skipped_files) if res.skipped_files else "-",
                    "\n".join(res.source_paths) if res.source_paths else "-",
                    "\n".join(res.target_paths) if res.target_paths else "-",
                    "; ".join(res.errors) if res.errors else "-",
                    res.extraction_timestamp,
                ]

                for i, val in enumerate(row_values):
                    col_idx = start_col + i
                    cell = sheet.cell(row=row_idx, column=col_idx, value=val)
                    cell.border = THIN_BORDER
                    cell.font = FONT_DATA
                    cell.alignment = ALIGN_CENTER if i in (0, 1, 3, 5, 10) else ALIGN_LEFT

                    # Status cell styling
                    if i == 0:
                        if res.status == ExtractionStatus.FOUND_COPIED.value:
                            cell.fill = FILL_SUCCESS
                            cell.font = FONT_SUCCESS
                        elif res.status in (ExtractionStatus.PARTIAL_MATCH.value, ExtractionStatus.SKIPPED_FILTERED.value):
                            cell.fill = FILL_WARNING
                            cell.font = FONT_WARNING
                        else:
                            cell.fill = FILL_ERROR
                            cell.font = FONT_ERROR

            # 3. Adjust Column Widths
            for col_idx in range(start_col, start_col + len(RESULT_COLUMNS)):
                col_letter = get_column_letter(col_idx)
                # Compute length based on header or min width
                header_title = RESULT_COLUMNS[col_idx - start_col]
                min_w = max(len(header_title) + 4, 15)
                if "Paths" in header_title or "Filenames" in header_title:
                    min_w = max(min_w, 35)
                sheet.column_dimensions[col_letter].width = min_w

            # 4. Attach Summary Sheet
            self._write_summary_sheet(wb, job_result)

            # Ensure output directory exists
            Path(self.output_excel_path).parent.mkdir(parents=True, exist_ok=True)
            wb.save(self.output_excel_path)
            logger.info(f"Extraction results saved successfully to {self.output_excel_path}")
            return self.output_excel_path
        finally:
            wb.close()

    def _write_summary_sheet(self, wb: openpyxl.Workbook, job: ExtractionJobResult) -> None:
        """Adds a clean Executive Summary worksheet to the workbook."""
        summary_name = "Extraction Summary"
        if summary_name in wb.sheetnames:
            del wb[summary_name]

        # Insert as first sheet
        ws = wb.create_sheet(title=summary_name, index=0)
        ws.views.sheetView[0].showGridLines = True

        # Title
        ws.merge_cells("B2:E2")
        title_cell = ws["B2"]
        title_cell.value = "Invoice Locator — Batch Extraction Summary"
        title_cell.font = Font(name="Segoe UI", size=14, bold=True, color="0F172A")
        title_cell.alignment = Alignment(vertical="center")

        subtitle = ws["B3"]
        subtitle.value = f"Executed on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Target: {job.target_folder}"
        subtitle.font = Font(name="Segoe UI", size=10, italic=True, color="64748B")

        # Key Metrics Table
        metrics = [
            ("Total Rows Processed", job.total_rows, "0F172A", None),
            ("Rows Successfully Copied", job.rows_found, "0F5132", FILL_SUCCESS),
            ("Rows with Partial Match", job.rows_partial, "664D03", FILL_WARNING),
            ("Rows Not Found", job.rows_not_found, "842029", FILL_ERROR),
            ("Rows with Errors", job.rows_errored, "842029", None),
            ("Total Files Copied to Target", job.total_files_copied, "0F172A", None),
            ("Total Files Skipped", job.total_files_skipped, "64748B", None),
            ("Total Processing Time", f"{job.elapsed_seconds:.2f} seconds", "0F172A", None),
            ("Target Directory", job.target_folder, "0F172A", None),
            ("Output Excel Report", Path(self.output_excel_path).name, "0F172A", None),
        ]

        # Header
        ws["B5"] = "Metric"
        ws["C5"] = "Value"
        for col_let in ("B", "C"):
            c = ws[f"{col_let}5"]
            c.fill = FILL_HEADER
            c.font = FONT_HEADER
            c.alignment = ALIGN_CENTER
            c.border = THIN_BORDER

        for row_i, (metric_name, val, text_color, fill) in enumerate(metrics, start=6):
            c_name = ws[f"B{row_i}"]
            c_val = ws[f"C{row_i}"]

            c_name.value = metric_name
            c_name.font = Font(name="Segoe UI", size=10, bold=True, color="334155")
            c_name.border = THIN_BORDER
            c_name.alignment = ALIGN_LEFT

            c_val.value = val
            c_val.font = Font(name="Segoe UI", size=10, bold=True, color=text_color)
            c_val.border = THIN_BORDER
            c_val.alignment = ALIGN_CENTER if not isinstance(val, str) or len(str(val)) < 20 else ALIGN_LEFT
            if fill:
                c_val.fill = fill

        ws.column_dimensions["A"].width = 4
        ws.column_dimensions["B"].width = 30
        ws.column_dimensions["C"].width = 45
