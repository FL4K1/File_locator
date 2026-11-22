import threading
from typing import Optional

from PySide6.QtCore import QObject, Signal

from app.application.extraction_service import ExtractionService
from app.domain.enums import ConflictStrategy
from app.domain.models import ExtractionJobResult
from app.infrastructure.logging.logger import get_logger

logger = get_logger("extraction_worker")


class ExtractionWorker(QObject):
    """
    Background worker that runs batch invoice extraction on a dedicated QThread.
    """

    progress = Signal(int, int, str)  # current_row, total_rows, status_message
    completed = Signal(object)  # ExtractionJobResult
    failed = Signal(str)  # error_message

    def __init__(
        self,
        extraction_service: ExtractionService,
        input_excel_path: str,
        target_folder: str,
        conflict_strategy: ConflictStrategy = ConflictStrategy.RENAME,
        output_excel_path: Optional[str] = None,
    ):
        super().__init__()
        self.extraction_service = extraction_service
        self.input_excel_path = input_excel_path
        self.target_folder = target_folder
        self.conflict_strategy = conflict_strategy
        self.output_excel_path = output_excel_path
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        """Signals worker to gracefully abort processing."""
        logger.info("Extraction cancel requested by user.")
        self._cancel_event.set()

    def run(self) -> None:
        try:
            logger.info(
                f"Starting batch extraction worker for manifest '{self.input_excel_path}' -> '{self.target_folder}'"
            )
            job_result = self.extraction_service.execute_extraction(
                input_excel_path=self.input_excel_path,
                target_folder=self.target_folder,
                conflict_strategy=self.conflict_strategy,
                output_excel_path=self.output_excel_path,
                progress_callback=self._on_progress,
                cancel_event=self._cancel_event,
            )
            self.completed.emit(job_result)
        except Exception as e:
            logger.error(f"Extraction worker error: {e}", exc_info=True)
            self.failed.emit(str(e))

    def _on_progress(self, current: int, total: int, msg: str) -> None:
        self.progress.emit(current, total, msg)
