from PySide6.QtCore import QObject, QThread, Signal

from app.application.indexing_service import IndexingService
from app.domain.models import ScanProgress, ScanRun
from app.infrastructure.logging.logger import get_logger

logger = get_logger("indexing_worker")


class IndexingWorker(QObject):
    progress = Signal(object)  # ScanProgress
    completed = Signal(object)  # ScanRun
    failed = Signal(str)

    def __init__(self, indexing_service: IndexingService, root_id: int):
        super().__init__()
        self.indexing_service = indexing_service
        self.root_id = root_id

    def run(self) -> None:
        try:
            scan_run = self.indexing_service.scan_root(
                root_id=self.root_id,
                progress_callback=self._on_progress,
            )
            self.completed.emit(scan_run)
        except Exception as e:
            logger.error(f"Worker indexing error for root {self.root_id}: {e}", exc_info=True)
            self.failed.emit(str(e))

    def _on_progress(self, prog: ScanProgress) -> None:
        self.progress.emit(prog)


def run_indexing_task(
    indexing_service: IndexingService,
    root_id: int,
    on_progress=None,
    on_completed=None,
    on_failed=None,
) -> QThread:
    thread = QThread()
    worker = IndexingWorker(indexing_service, root_id)
    worker.moveToThread(thread)

    thread.started.connect(worker.run)
    if on_progress:
        worker.progress.connect(on_progress)
    if on_completed:
        worker.completed.connect(on_completed)
    if on_failed:
        worker.failed.connect(on_failed)

    worker.completed.connect(thread.quit)
    worker.failed.connect(thread.quit)
    worker.completed.connect(worker.deleteLater)
    worker.failed.connect(worker.deleteLater)
    thread.finished.connect(thread.deleteLater)

    thread.start()
    return thread
