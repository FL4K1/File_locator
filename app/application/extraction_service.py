import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional, Set, Tuple

from app.application.search_service import SearchService
from app.config.settings import AppSettings
from app.domain.enums import ConflictStrategy, ExtractionStatus, MatchType, SearchMode
from app.domain.models import (
    ExtractionJobResult,
    ExtractionRequest,
    ExtractionRowResult,
    SearchResult,
)
from app.infrastructure.excel.excel_parser import ExcelManifestParser
from app.infrastructure.excel.excel_writer import ExcelResultWriter
from app.infrastructure.filesystem.file_copier import FileCopier
from app.infrastructure.logging.logger import get_logger

logger = get_logger("extraction_service")


class ExtractionService:
    """
    Core application service for batch invoice extraction from Excel manifests.
    """

    def __init__(self, search_service: SearchService, settings: Optional[AppSettings] = None):
        self.search_service = search_service
        self.settings = settings or AppSettings()

    def execute_extraction(
        self,
        input_excel_path: str,
        target_folder: str,
        conflict_strategy: ConflictStrategy = ConflictStrategy.RENAME,
        output_excel_path: Optional[str] = None,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> ExtractionJobResult:
        """
        Executes the full batch extraction pipeline.
        """
        start_time = time.perf_counter()

        # 1. Validate Target Folder
        target_p = Path(target_folder).resolve()
        try:
            target_p.mkdir(parents=True, exist_ok=True)
            # Test write access
            test_file = target_p / ".write_test"
            test_file.touch()
            test_file.unlink()
        except Exception as e:
            raise PermissionError(f"Cannot write to target directory '{target_folder}': {e}")

        # 2. Parse Excel Manifest
        if progress_callback:
            progress_callback(0, 0, "Reading Excel manifest...")

        parser = ExcelManifestParser(input_excel_path)
        requests, warnings = parser.parse()

        if warnings:
            for w in warnings:
                logger.warning(w)

        total_requests = len(requests)
        if total_requests == 0:
            raise ValueError("No valid invoice lookup rows found in the Excel manifest.")

        # 3. Setup File Copier
        copier = FileCopier(target_folder=str(target_p), conflict_strategy=conflict_strategy)

        row_results: List[ExtractionRowResult] = []
        rows_found = 0
        rows_partial = 0
        rows_not_found = 0
        rows_errored = 0
        total_files_copied = 0
        total_files_skipped = 0

        # 4. Process Each Manifest Row
        for idx, req in enumerate(requests, start=1):
            if cancel_event and cancel_event.is_set():
                logger.info(f"Extraction job cancelled by user at row {idx}/{total_requests}.")
                break

            if progress_callback:
                progress_callback(idx, total_requests, f"Searching '{req.invoice_name}' (Row {idx}/{total_requests})...")

            row_res = self._process_single_row(req, copier)
            row_results.append(row_res)

            # Update tally
            if row_res.status == ExtractionStatus.FOUND_COPIED.value:
                rows_found += 1
            elif row_res.status == ExtractionStatus.PARTIAL_MATCH.value:
                rows_partial += 1
            elif row_res.status == ExtractionStatus.NOT_FOUND.value:
                rows_not_found += 1
            elif row_res.status in (ExtractionStatus.FILE_ACCESS_ERROR.value, ExtractionStatus.SKIPPED_FILTERED.value):
                rows_errored += 1

            total_files_copied += row_res.files_copied
            total_files_skipped += len(row_res.skipped_files)

        elapsed = time.perf_counter() - start_time

        # 5. Build Initial Job Result
        job_result = ExtractionJobResult(
            total_rows=len(row_results),
            rows_found=rows_found,
            rows_partial=rows_partial,
            rows_not_found=rows_not_found,
            rows_errored=rows_errored,
            total_files_copied=total_files_copied,
            total_files_skipped=total_files_skipped,
            elapsed_seconds=elapsed,
            output_excel_path="",
            target_folder=str(target_p),
            row_results=row_results,
        )

        # 6. Write Results to Output Excel
        if progress_callback:
            progress_callback(total_requests, total_requests, "Writing updated Excel report...")

        writer = ExcelResultWriter(
            input_excel_path=input_excel_path,
            output_excel_path=output_excel_path,
        )
        saved_path = writer.write_results(row_results, job_result)
        job_result.output_excel_path = saved_path

        if progress_callback:
            progress_callback(total_requests, total_requests, "Extraction complete!")

        logger.info(
            f"Extraction completed in {elapsed:.2f}s: {total_files_copied} files copied across {len(row_results)} rows."
        )
        return job_result

    def _process_single_row(self, req: ExtractionRequest, copier: FileCopier) -> ExtractionRowResult:
        """
        Executes search, filtering, and copying for one manifest row.
        """
        query_text = req.invoice_name.strip()

        # Step 1: Perform search without extension filter to capture all matching variants (PDF, Excel, etc.)
        all_matches = self.search_service.search(
            raw_query=query_text,
            mode=req.match_mode,
            extension_filter=None,  # Query broadly to detect all formats
            limit=100,
        )

        # Fallback: if user supplied stem with extension like INV-01.pdf and no matches found, try stem
        stem, ext = os.path.splitext(query_text)
        if not all_matches and ext:
            all_matches = self.search_service.search(
                raw_query=stem,
                mode=req.match_mode,
                extension_filter=None,
                limit=100,
            )

        if not all_matches:
            return ExtractionRowResult(
                row_index=req.row_index,
                invoice_name=req.invoice_name,
                status=ExtractionStatus.NOT_FOUND.value,
                files_copied=0,
                total_matches_found=0,
            )

        # Step 2: Separate matches matching user's requested file type from skipped variants
        selected_candidates: List[SearchResult] = []
        skipped_candidates: List[str] = []

        for m in all_matches:
            ext_lower = m.extension.lower()
            if req.file_type_filter:
                if ext_lower in req.file_type_filter:
                    selected_candidates.append(m)
                else:
                    skipped_candidates.append(
                        f"{m.filename} (skipped: {m.display_extension} format not requested)"
                    )
            else:
                selected_candidates.append(m)

        if not selected_candidates:
            # Matches exist on disk, but none matched the requested format filter
            return ExtractionRowResult(
                row_index=req.row_index,
                invoice_name=req.invoice_name,
                status=ExtractionStatus.SKIPPED_FILTERED.value,
                files_copied=0,
                total_matches_found=len(all_matches),
                skipped_files=skipped_candidates,
            )

        # Step 3: Apply Priority Selection
        selected_to_copy = self._apply_priority(selected_candidates, req.priority)

        # If priority filtered out some candidates, add them to skipped_files
        selected_ids = {s.file_id for s in selected_to_copy}
        for cand in selected_candidates:
            if cand.file_id not in selected_ids:
                skipped_candidates.append(f"{cand.filename} (skipped by '{req.priority}' priority)")

        # Step 4: Copy Files
        copied_filenames: List[str] = []
        copied_file_types: List[str] = []
        match_types: List[str] = []
        source_paths: List[str] = []
        target_paths: List[str] = []
        errors: List[str] = []

        for match_item in selected_to_copy:
            copy_res = copier.copy_file(match_item.absolute_path)
            if copy_res.success:
                dest_p = Path(copy_res.target_path)
                copied_filenames.append(dest_p.name)
                copied_file_types.append(match_item.display_extension)

                # Format human readable match type
                mt_desc = self._format_match_type(match_item.match_type)
                match_types.append(mt_desc)

                source_paths.append(copy_res.source_path)
                target_paths.append(copy_res.target_path)
            else:
                errors.append(f"{match_item.filename}: {copy_res.error}")

        # Step 5: Determine Final Status
        if not copied_filenames and errors:
            status = ExtractionStatus.FILE_ACCESS_ERROR.value
        elif any("Partial" in mt or "Contains" in mt or "Prefix" in mt for mt in match_types):
            status = ExtractionStatus.PARTIAL_MATCH.value
        else:
            status = ExtractionStatus.FOUND_COPIED.value

        return ExtractionRowResult(
            row_index=req.row_index,
            invoice_name=req.invoice_name,
            status=status,
            files_copied=len(copied_filenames),
            copied_filenames=copied_filenames,
            copied_file_types=copied_file_types,
            match_types=match_types,
            total_matches_found=len(all_matches),
            skipped_files=skipped_candidates,
            source_paths=source_paths,
            target_paths=target_paths,
            errors=errors,
        )

    @staticmethod
    def _apply_priority(candidates: List[SearchResult], priority: str) -> List[SearchResult]:
        if not candidates or priority == "all":
            return candidates

        if priority == "first":
            # Matches are already ordered by match rank (exact stem/filename first)
            return [candidates[0]]
        elif priority == "newest":
            sorted_by_date = sorted(candidates, key=lambda c: c.modified_at_ns, reverse=True)
            return [sorted_by_date[0]]
        elif priority == "largest":
            sorted_by_size = sorted(candidates, key=lambda c: c.file_size, reverse=True)
            return [sorted_by_size[0]]
        return candidates

    @staticmethod
    def _format_match_type(match_type: MatchType) -> str:
        if match_type == MatchType.EXACT_FILENAME:
            return "Exact Filename"
        elif match_type == MatchType.EXACT_STEM:
            return "Exact Stem"
        elif match_type == MatchType.PREFIX:
            return "Prefix"
        elif match_type == MatchType.CONTAINS:
            return "Contains (Partial)"
        return str(match_type.value)
