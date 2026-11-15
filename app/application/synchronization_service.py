import threading
import time
from typing import Optional

from app.config.settings import AppSettings
from app.domain.interfaces import IFileRepository, IRootRepository
from app.infrastructure.filesystem.watcher import FilesystemWatcherManager
from app.infrastructure.logging.logger import get_logger
from app.infrastructure.synchronization.event_processor import EventDebouncer
from app.infrastructure.synchronization.reconciliation import IncrementalReconciler

logger = get_logger("synchronization_service")


import os
import threading
import time
from typing import Callable, Optional

from app.config.settings import AppSettings
from app.domain.enums import FileStatus, SyncStatus
from app.domain.interfaces import IFileRepository, IRootRepository
from app.infrastructure.filesystem.watcher import FilesystemWatcherManager
from app.infrastructure.logging.logger import get_logger
from app.infrastructure.synchronization.event_processor import EventDebouncer
from app.infrastructure.synchronization.reconciliation import IncrementalReconciler

logger = get_logger("synchronization_service")


class SynchronizationService:
    def __init__(
        self,
        root_repo: IRootRepository,
        file_repo: IFileRepository,
        indexing_service: Optional[object] = None,
        settings: Optional[AppSettings] = None,
    ):
        self.root_repo = root_repo
        self.file_repo = file_repo
        self.indexing_service = indexing_service
        self.settings = settings or AppSettings()
        self.debouncer = EventDebouncer(
            debounce_window_sec=self.settings.debounce_delay_ms / 1000.0
        )
        self.watcher_manager = FilesystemWatcherManager(
            debouncer=self.debouncer,
            supported_extensions=self.settings.supported_extensions,
            error_callback=self._on_watcher_error,
        )
        self.reconciler = IncrementalReconciler(root_repo=root_repo, file_repo=file_repo)
        self._worker_thread: Optional[threading.Thread] = None
        self._reconciliation_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._running = False
        self.on_reconciliation_finished: Optional[Callable[[], None]] = None

    def start(self, reconcile_on_startup: bool = True) -> None:
        if self._running:
            return
        self._running = True
        self._stop_event.clear()
        self.watcher_manager.start()

        # Watch all enabled roots
        self.sync_active_watches()

        # Start drain loop
        self._worker_thread = threading.Thread(
            target=self._event_drain_loop,
            name="SyncDrainThread",
            daemon=True,
        )
        self._worker_thread.start()
        logger.info("Synchronization service started")

        # Startup reconciliation: mark roots as pending and files as stale, then reconcile in background
        if reconcile_on_startup and self.indexing_service:
            roots = self.root_repo.get_all_roots()
            for root in roots:
                if root.enabled and root.id is not None:
                    root.synchronization_status = SyncStatus.SYNC_PENDING.value
                    self.root_repo.update_root(root)
                    self.file_repo.mark_all_files_status(root.id, FileStatus.STALE.value)

            self._reconciliation_thread = threading.Thread(
                target=self._startup_reconciliation_worker,
                name="StartupReconcileThread",
                daemon=True,
            )
            self._reconciliation_thread.start()
            logger.info("Background startup reconciliation thread started")

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._stop_event.set()
        self.watcher_manager.stop()
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=3.0)
        if self._reconciliation_thread and self._reconciliation_thread.is_alive():
            self._reconciliation_thread.join(timeout=3.0)
        logger.info("Synchronization service stopped")

    def _startup_reconciliation_worker(self) -> None:
        if not self.indexing_service:
            return
        roots = self.root_repo.get_all_roots()
        for root in roots:
            if self._stop_event.is_set():
                break
            if not root.enabled or root.id is None:
                continue
            if not os.path.isdir(root.absolute_path):
                root.synchronization_status = SyncStatus.ERROR.value
                self.root_repo.update_root(root)
                logger.warning(f"Root #{root.id} '{root.absolute_path}' is not accessible on startup.")
                continue

            try:
                logger.info(f"Running startup reconciliation for root #{root.id} ({root.display_name})...")
                self.indexing_service.scan_root(root.id)
                fresh_root = self.root_repo.get_root(root.id)
                if fresh_root:
                    fresh_root.synchronization_status = SyncStatus.VERIFIED.value
                    self.root_repo.update_root(fresh_root)
                logger.info(f"Startup reconciliation complete for root #{root.id}.")
            except Exception as e:
                logger.error(f"Error during startup reconciliation for root #{root.id}: {e}", exc_info=True)

        if self.on_reconciliation_finished:
            try:
                self.on_reconciliation_finished()
            except Exception:
                pass

    def _on_watcher_error(self, root_id: int, err: str) -> None:
        logger.warning(f"Watcher error on root #{root_id}: {err}. Flagging root for reconciliation.")
        root = self.root_repo.get_root(root_id)
        if root:
            root.synchronization_status = SyncStatus.NEEDS_RECONCILIATION.value
            self.root_repo.update_root(root)
            if self.indexing_service:
                t = threading.Thread(
                    target=self._reconcile_single_root,
                    args=(root_id,),
                    daemon=True,
                    name=f"ReconcileRootThread-{root_id}",
                )
                t.start()

    def _reconcile_single_root(self, root_id: int) -> None:
        if not self.indexing_service:
            return
        root = self.root_repo.get_root(root_id)
        if not root or not root.enabled or not os.path.isdir(root.absolute_path):
            return
        try:
            logger.info(f"Executing automatic reconciliation scan for root #{root_id} due to watcher error/overflow...")
            self.indexing_service.scan_root(root_id)
            fresh_root = self.root_repo.get_root(root_id)
            if fresh_root:
                fresh_root.synchronization_status = SyncStatus.VERIFIED.value
                self.root_repo.update_root(fresh_root)
            logger.info(f"Reconciliation scan completed successfully for root #{root_id}.")
        except Exception as e:
            logger.error(f"Error during automatic reconciliation for root #{root_id}: {e}", exc_info=True)

    def sync_active_watches(self) -> None:
        roots = self.root_repo.get_all_roots()
        for root in roots:
            if root.enabled and root.id is not None:
                self.watcher_manager.watch_root(root.id, root.absolute_path)
            elif not root.enabled and root.id is not None:
                self.watcher_manager.unwatch_root(root.id)

    def watch_root(self, root_id: int, root_path: str) -> bool:
        return self.watcher_manager.watch_root(root_id, root_path)

    def unwatch_root(self, root_id: int) -> None:
        self.watcher_manager.unwatch_root(root_id)

    def _event_drain_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                ready_events = self.debouncer.extract_ready_events()
                for ev in ready_events:
                    self.reconciler.process_event(ev)
            except Exception as e:
                logger.error(f"Error in synchronization drain loop: {e}", exc_info=True)
            time.sleep(0.1)
