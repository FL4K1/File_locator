import os
import sys
import threading
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator, List, Optional, Set

from app.config.settings import AppSettings
from app.domain.enums import FileStatus, SupportedExtension
from app.domain.models import IndexedFile, ScanProgress
from app.infrastructure.filesystem.file_identity import get_file_identity, is_reparse_point_or_symlink
from app.infrastructure.filesystem.path_utils import (
    get_relative_path,
    is_hidden_or_system,
    normalize_filename_and_stem,
    to_windows_long_path,
)
from app.infrastructure.logging.logger import get_logger

logger = get_logger("scanner")


class DirectoryScanner:
    """
    High-performance iterative filesystem scanner using os.scandir().
    Buffers records and yields batches of IndexedFile models.
    """

    def __init__(
        self,
        settings: Optional[AppSettings] = None,
        cancel_event: Optional[threading.Event] = None,
    ):
        self.settings = settings or AppSettings()
        self.cancel_event = cancel_event or threading.Event()
        self.supported_exts = {e.lower() for e in self.settings.supported_extensions}
        self.excluded_names = {n.lower() for n in self.settings.excluded_directory_names}

    def scan_root(
        self,
        root_id: int,
        root_path: str,
        scan_id: int,
        progress_callback: Optional[Callable[[ScanProgress], None]] = None,
        batch_size: Optional[int] = None,
    ) -> Iterator[List[IndexedFile]]:
        """
        Iteratively scan the root path using an explicit directory stack (deque).
        Yields batches of IndexedFile.
        """
        actual_batch_size = batch_size or self.settings.batch_size
        batch: List[IndexedFile] = []
        stack: deque[str] = deque([root_path])

        files_discovered = 0
        files_indexed = 0
        errors_count = 0

        logger.info(f"Starting scan for root_id={root_id}, root_path='{root_path}', scan_id={scan_id}")

        while stack:
            if self.cancel_event.is_set():
                logger.warning(f"Scan cancelled for root_id={root_id}")
                break

            current_dir = stack.pop()
            long_current_dir = to_windows_long_path(current_dir)

            if progress_callback:
                progress_callback(
                    ScanProgress(
                        root_id=root_id,
                        current_directory=current_dir,
                        files_discovered=files_discovered,
                        files_indexed=files_indexed,
                        errors_count=errors_count,
                        is_complete=False,
                        status_message=f"Scanning: {os.path.basename(current_dir) or current_dir}",
                    )
                )

            try:
                with os.scandir(long_current_dir) as iterator:
                    for entry in iterator:
                        if self.cancel_event.is_set():
                            break

                        name_lower = entry.name.lower()

                        # Check exclusions
                        if name_lower in self.excluded_names:
                            continue

                        # Check hidden files
                        if not self.settings.include_hidden and is_hidden_or_system(entry):
                            continue

                        try:
                            # Reparse points / symlinks check
                            if not self.settings.follow_symlinks and is_reparse_point_or_symlink(entry):
                                continue

                            if entry.is_dir(follow_symlinks=False):
                                stack.append(entry.path)
                            elif entry.is_file(follow_symlinks=False):
                                _, ext = os.path.splitext(name_lower)
                                if ext in self.supported_exts:
                                    files_discovered += 1
                                    file_model = self._create_file_model(
                                        entry=entry,
                                        root_id=root_id,
                                        root_path=root_path,
                                        scan_id=scan_id,
                                    )
                                    if file_model:
                                        batch.append(file_model)
                                        files_indexed += 1

                                        if len(batch) >= actual_batch_size:
                                            yield batch
                                            batch = []
                        except (PermissionError, FileNotFoundError, OSError) as entry_err:
                            errors_count += 1
                            logger.debug(f"Entry error skipping {entry.name}: {entry_err}")
                            continue

            except (PermissionError, FileNotFoundError, OSError) as dir_err:
                errors_count += 1
                logger.warning(f"Unable to read directory '{current_dir}': {dir_err}")
                continue

        # Yield any remaining files in the last batch
        if batch:
            yield batch

        if progress_callback:
            progress_callback(
                ScanProgress(
                    root_id=root_id,
                    current_directory="",
                    files_discovered=files_discovered,
                    files_indexed=files_indexed,
                    errors_count=errors_count,
                    is_complete=True,
                    status_message=f"Complete. Found {files_indexed} invoices.",
                )
            )

        logger.info(
            f"Scan finished for root_id={root_id}: discovered={files_discovered}, "
            f"indexed={files_indexed}, errors={errors_count}"
        )

    def _create_file_model(
        self,
        entry: os.DirEntry,
        root_id: int,
        root_path: str,
        scan_id: int,
    ) -> Optional[IndexedFile]:
        try:
            stat_res = entry.stat(follow_symlinks=False)
            norm_filename, norm_stem, ext = normalize_filename_and_stem(entry.name)
            rel_path = get_relative_path(root_path, entry.path)
            vol_id, file_id = get_file_identity(entry)

            # Modified timestamp in nanoseconds
            mtime_ns = getattr(stat_res, "st_mtime_ns", int(stat_res.st_mtime * 1e9))

            now_iso = datetime.now().isoformat()
            return IndexedFile(
                id=None,
                root_id=root_id,
                filename=entry.name,
                normalized_filename=norm_filename,
                normalized_stem=norm_stem,
                extension=ext,
                relative_path=rel_path,
                file_size=stat_res.st_size,
                modified_at_ns=mtime_ns,
                volume_id=vol_id,
                file_id=file_id,
                last_seen_scan_id=scan_id,
                status=FileStatus.AVAILABLE.value,
                indexed_at=now_iso,
                updated_at=now_iso,
            )
        except (FileNotFoundError, PermissionError, OSError):
            return None
