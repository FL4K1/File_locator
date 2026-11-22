from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from app.domain.enums import (
    ConflictStrategy,
    ExtractionStatus,
    FileStatus,
    MatchType,
    ScanStatus,
    SearchMode,
    SyncStatus,
)


@dataclass(slots=True)
class RootDirectory:
    id: Optional[int]
    absolute_path: str
    display_name: str
    filesystem_type: str = "NTFS"
    volume_identity: Optional[str] = None
    enabled: bool = True
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    last_successful_scan: Optional[str] = None
    synchronization_status: str = SyncStatus.IDLE.value


@dataclass(slots=True)
class IndexedFile:
    id: Optional[int]
    root_id: int
    filename: str
    normalized_filename: str
    normalized_stem: str
    extension: str
    relative_path: str
    file_size: int = 0
    modified_at_ns: int = 0
    volume_id: Optional[str] = None
    file_id: Optional[str] = None
    last_seen_scan_id: Optional[int] = None
    status: str = FileStatus.AVAILABLE.value
    indexed_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass(slots=True)
class SearchResult:
    file_id: int
    root_id: int
    root_path: str
    filename: str
    extension: str
    relative_path: str
    absolute_path: str
    file_size: int
    modified_at_ns: int
    match_type: MatchType
    status: str

    @property
    def display_extension(self) -> str:
        return self.extension.upper().lstrip(".")

    @property
    def is_pdf(self) -> bool:
        return self.extension.lower() == ".pdf"

    @property
    def is_excel(self) -> bool:
        return self.extension.lower() in {".xls", ".xlsx", ".xlsm"}

    @property
    def is_verified(self) -> bool:
        return self.status == FileStatus.AVAILABLE.value

    @property
    def is_stale(self) -> bool:
        return self.status in (FileStatus.STALE.value, FileStatus.UNVERIFIED.value)

    @property
    def is_missing(self) -> bool:
        return self.status in (FileStatus.MISSING.value, FileStatus.DELETED.value)


@dataclass(slots=True)
class ScanRun:
    id: Optional[int]
    root_id: int
    started_at: str = field(default_factory=lambda: datetime.now().isoformat())
    completed_at: Optional[str] = None
    status: str = ScanStatus.RUNNING.value
    files_discovered: int = 0
    files_inserted: int = 0
    files_updated: int = 0
    files_removed: int = 0
    skipped_directories: int = 0
    errors_count: int = 0
    scan_duration_ms: int = 0


@dataclass(slots=True)
class ScanProgress:
    root_id: int
    current_directory: str = ""
    files_discovered: int = 0
    files_indexed: int = 0
    errors_count: int = 0
    is_complete: bool = False
    status_message: str = ""


@dataclass(slots=True)
class SearchQuery:
    raw_query: str
    normalized_term: str = ""
    mode: SearchMode = SearchMode.ALL
    extension_filter: Optional[set[str]] = None
    limit: int = 100
    offset: int = 0


@dataclass(slots=True)
class ExtractionRequest:
    """One row from the input Excel manifest."""
    row_index: int
    invoice_name: str
    file_type_filter: Optional[set[str]] = None
    match_mode: SearchMode = SearchMode.ALL
    priority: str = "all"
    original_row_data: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ExtractionRowResult:
    """Result of processing one ExtractionRequest row."""
    row_index: int
    invoice_name: str
    status: str
    files_copied: int = 0
    copied_filenames: list[str] = field(default_factory=list)
    copied_file_types: list[str] = field(default_factory=list)
    match_types: list[str] = field(default_factory=list)
    total_matches_found: int = 0
    skipped_files: list[str] = field(default_factory=list)
    source_paths: list[str] = field(default_factory=list)
    target_paths: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    extraction_timestamp: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


@dataclass(slots=True)
class ExtractionJobResult:
    """Summary of the entire batch extraction job."""
    total_rows: int = 0
    rows_found: int = 0
    rows_partial: int = 0
    rows_not_found: int = 0
    rows_errored: int = 0
    total_files_copied: int = 0
    total_files_skipped: int = 0
    elapsed_seconds: float = 0.0
    output_excel_path: str = ""
    target_folder: str = ""
    row_results: list[ExtractionRowResult] = field(default_factory=list)

