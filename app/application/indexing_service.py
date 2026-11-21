import os
import threading
import time
from datetime import datetime
from typing import Callable, Optional

from app.config.settings import AppSettings
from app.domain.enums import ScanStatus, SyncStatus
from app.domain.exceptions import RootDirectoryError, ScanInterruptedError
from app.domain.interfaces import IFileRepository, IRootRepository, IScanRunRepository
from app.domain.models import ScanProgress, ScanRun
from app.infrastructure.filesystem.scanner import DirectoryScanner
from app.infrastructure.logging.logger import get_logger

logger = get_logger("indexing_service")


class IndexingService:
    def __init__(
        self,
        root_repo: IRootRepository,
        file_repo: IFileRepository,
        scan_repo: IScanRunRepository,
        settings: Optional[AppSettings] = None,
    ):
        self.root_repo = root_repo
        self.file_repo = file_repo
        self.scan_repo = scan_repo
        self.settings = settings or AppSettings()
        self._cancel_event = threading.Event()
        self._current_scanner: Optional[DirectoryScanner] = None
        self._is_scanning = False

    @property
    def is_scanning(self) -> bool:
        return self._is_scanning

    def cancel_scan(self) -> None:
        if self._is_scanning:
            logger.info("Cancelling active scan...")
            self._cancel_event.set()

    def scan_root(
        self,
        root_id: int,
        progress_callback: Optional[Callable[[ScanProgress], None]] = None,
        batch_size: Optional[int] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> ScanRun:
        root = self.root_repo.get_root(root_id)
        if not root:
            raise RootDirectoryError(f"Root with ID {root_id} does not exist.")

        if not os.path.isdir(root.absolute_path):
            raise RootDirectoryError(f"Root path '{root.absolute_path}' is not accessible.")

        if cancel_event is not None:
            self._cancel_event = cancel_event
        else:
            if not self._cancel_event.is_set():
                self._cancel_event.clear()
        self._is_scanning = True
        self._current_scanner = DirectoryScanner(
            settings=self.settings,
            cancel_event=self._cancel_event,
        )

        scan_id = self.scan_repo.create_scan_run(root_id)
        scan_run = self.scan_repo.get_scan_run(scan_id)
        assert scan_run is not None

        # Update root status
        root.synchronization_status = SyncStatus.SYNCING.value
        self.root_repo.update_root(root)

        start_time = time.perf_counter()
        files_discovered = 0
        files_inserted = 0
        files_updated = 0
        errors_count = 0

        try:
            for batch in self._current_scanner.scan_root(
                root_id=root_id,
                root_path=root.absolute_path,
                scan_id=scan_id,
                progress_callback=progress_callback,
                batch_size=batch_size,
            ):
                if self._cancel_event.is_set():
                    break

                # Guard: ensure root was not deleted mid-scan by user
                if not self.root_repo.get_root(root_id):
                    logger.warning(f"Root #{root_id} was removed mid-scan. Aborting scan #{scan_id}.")
                    raise ScanInterruptedError(f"Root #{root_id} was removed during scan.")

                files_discovered += len(batch)
                ins, ups = self.file_repo.batch_upsert(batch)
                files_inserted += ins
                files_updated += ups

            elapsed_ms = int((time.perf_counter() - start_time) * 1000)
            now_iso = datetime.now().isoformat()

            if self._cancel_event.is_set():
                scan_run.status = ScanStatus.INTERRUPTED.value
                scan_run.completed_at = now_iso
                scan_run.files_discovered = files_discovered
                scan_run.files_inserted = files_inserted
                scan_run.files_updated = files_updated
                scan_run.scan_duration_ms = elapsed_ms
                self.scan_repo.update_scan_run(scan_run)

                root.synchronization_status = SyncStatus.NEEDS_RECONCILIATION.value
                self.root_repo.update_root(root)
                raise ScanInterruptedError("Indexing scan was interrupted by user or shutdown.")

            # Scan completed safely - now reconcile missing records
            # Section 5 requirement: Only reconcile globally missing files after a complete successful scan.
            removed_count = self.file_repo.delete_missing_files_for_scan(root_id, scan_id)

            scan_run.status = ScanStatus.COMPLETED.value
            scan_run.completed_at = now_iso
            scan_run.files_discovered = files_discovered
            scan_run.files_inserted = files_inserted
            scan_run.files_updated = files_updated
            scan_run.files_removed = removed_count
            scan_run.scan_duration_ms = elapsed_ms
            self.scan_repo.update_scan_run(scan_run)

            root.last_successful_scan = now_iso
            root.synchronization_status = SyncStatus.VERIFIED.value
            self.root_repo.update_root(root)

            logger.info(
                f"Scan {scan_id} finished: discovered={files_discovered}, "
                f"reconciled_removed={removed_count}, duration={elapsed_ms}ms"
            )
            return scan_run

        except Exception as e:
            if not isinstance(e, ScanInterruptedError):
                logger.error(f"Error during scan: {e}", exc_info=True)
                scan_run.status = ScanStatus.FAILED.value
                scan_run.completed_at = datetime.now().isoformat()
                self.scan_repo.update_scan_run(scan_run)
                fresh_root = self.root_repo.get_root(root_id)
                if fresh_root:
                    fresh_root.synchronization_status = SyncStatus.ERROR.value
                    self.root_repo.update_root(fresh_root)
            raise
        finally:
            self._is_scanning = False
