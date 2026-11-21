from typing import Optional
from PySide6.QtCore import QObject, QThread, Signal

from app.application.indexing_service import IndexingService
from app.domain.models import ScanProgress, ScanRun
from app.infrastructure.logging.logger import get_logger

logger = get_logger("indexing_worker")


class IndexingWorker(QObject):
    progress = Signal(object)  # ScanProgress
    completed = Signal(int, object)  # root_id, ScanRun
    failed = Signal(int, str)  # root_id, error_message

    def __init__(self, indexing_service: IndexingService, root_id: int):
        super().__init__()
        self.indexing_service = indexing_service
        self.root_id = root_id

    def run(self) -> None:
        try:
            logger.info(f"IndexingWorker started for root #{self.root_id}")
            scan_run = self.indexing_service.scan_root(
                root_id=self.root_id,
                progress_callback=self._on_progress,
            )
            self.completed.emit(self.root_id, scan_run)
            logger.info(f"IndexingWorker successfully completed for root #{self.root_id}")
        except Exception as e:
            logger.error(f"Worker indexing error for root {self.root_id}: {e}", exc_info=True)
            self.failed.emit(self.root_id, str(e))

    def _on_progress(self, prog: ScanProgress) -> None:
        self.progress.emit(prog)


def run_indexing_task(
    indexing_service: IndexingService,
    root_id: int,
    parent: Optional[QObject] = None,
    on_progress=None,
    on_completed=None,
    on_failed=None,
) -> tuple[QThread, IndexingWorker]:
    """
    Spawns and returns a (QThread, IndexingWorker) tuple.
    Callers MUST retain the returned tuple to prevent premature Python GC of the running thread.
    """
    thread = QThread(parent)
    worker = IndexingWorker(indexing_service, root_id)
    worker.moveToThread(thread)

    thread.started.connect(worker.run)
    if on_progress:
        worker.progress.connect(on_progress)
    if on_completed:
        worker.completed.connect(on_completed)
    if on_failed:
        worker.failed.connect(on_failed)

    worker.completed.connect(lambda *args: thread.quit())
    worker.failed.connect(lambda *args: thread.quit())
    thread.finished.connect(worker.deleteLater)
    thread.finished.connect(thread.deleteLater)

    thread.start()
    return thread, worker
