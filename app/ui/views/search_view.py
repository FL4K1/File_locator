import time
from typing import List, Optional, Set

from PySide6.QtCore import QThread, QTimer, Qt
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.application.file_access_service import FileAccessService
from app.application.search_service import SearchService
from app.domain.enums import SearchMode
from app.domain.models import SearchResult
from app.infrastructure.logging.logger import get_logger
from app.ui.components.results_table import ResultsTable
from app.workers.search_worker import SearchWorker

logger = get_logger("search_view")


class SearchView(QWidget):
    def __init__(self, search_service: SearchService, parent=None):
        super().__init__(parent)
        self.search_service = search_service
        self.current_worker_thread: Optional[QThread] = None
        self.current_worker: Optional[SearchWorker] = None
        self._latest_request_id = 0

        # Debounce timer
        self.debounce_timer = QTimer(self)
        self.debounce_timer.setSingleShot(True)
        self.debounce_timer.setInterval(180)  # 180ms debounce
        self.debounce_timer.timeout.connect(self._trigger_search)

        self._setup_ui()

    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(16)

        # Header Title
        title_label = QLabel("Invoice Locator")
        title_label.setObjectName("viewTitle")
        subtitle_label = QLabel("Instant local search across PDF & Excel invoices")
        subtitle_label.setObjectName("viewSubtitle")
        main_layout.addWidget(title_label)
        main_layout.addWidget(subtitle_label)

        # Search Controls Card
        search_card = QFrame()
        search_card.setObjectName("cardFrame")
        card_layout = QVBoxLayout(search_card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(12)

        # Row 1: Search input box
        input_row = QHBoxLayout()
        input_row.setSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Enter invoice number (e.g. INV-2026-001) or filename...")
        self.search_input.setObjectName("searchInput")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._on_text_changed)
        self.search_input.returnPressed.connect(self._on_enter_pressed)
        input_row.addWidget(self.search_input, stretch=1)

        self.mode_combo = QComboBox()
        self.mode_combo.setObjectName("modeCombo")
        self.mode_combo.addItem("All Matches", SearchMode.ALL)
        self.mode_combo.addItem("Exact Only", SearchMode.EXACT)
        self.mode_combo.addItem("Prefix Only", SearchMode.PREFIX)
        self.mode_combo.currentIndexChanged.connect(lambda: self._trigger_search())
        input_row.addWidget(self.mode_combo)

        card_layout.addLayout(input_row)

        # Row 2: Extension filter pills
        filters_row = QHBoxLayout()
        filters_row.setSpacing(8)

        filter_label = QLabel("Filter:")
        filter_label.setStyleSheet("color: #94a3b8; font-weight: 500;")
        filters_row.addWidget(filter_label)

        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)

        self.btn_all = QPushButton("All Types")
        self.btn_all.setCheckable(True)
        self.btn_all.setChecked(True)
        self.filter_group.addButton(self.btn_all)
        filters_row.addWidget(self.btn_all)

        self.btn_pdf = QPushButton("PDF Only")
        self.btn_pdf.setCheckable(True)
        self.filter_group.addButton(self.btn_pdf)
        filters_row.addWidget(self.btn_pdf)

        self.btn_excel = QPushButton("Excel Only")
        self.btn_excel.setCheckable(True)
        self.filter_group.addButton(self.btn_excel)
        filters_row.addWidget(self.btn_excel)

        self.filter_group.buttonClicked.connect(lambda: self._trigger_search())
        filters_row.addStretch()

        # Toast / Status pill
        self.toast_label = QLabel("")
        self.toast_label.setObjectName("toastLabel")
        self.toast_label.setVisible(False)
        filters_row.addWidget(self.toast_label)

        card_layout.addLayout(filters_row)
        main_layout.addWidget(search_card)

        # Stats bar
        stats_layout = QHBoxLayout()
        self.results_summary_label = QLabel("Type an invoice number to search...")
        self.results_summary_label.setObjectName("summaryLabel")
        stats_layout.addWidget(self.results_summary_label)
        stats_layout.addStretch()
        main_layout.addLayout(stats_layout)

        # Results Table
        self.results_table = ResultsTable(self)
        self.results_table.copy_path_requested.connect(self._copy_path_to_clipboard)
        self.results_table.reveal_requested.connect(self._reveal_in_explorer)
        self.results_table.open_file_requested.connect(self._open_file)
        main_layout.addWidget(self.results_table, stretch=1)

    def focus_search_input(self) -> None:
        self.search_input.setFocus()
        self.search_input.selectAll()

    def _on_text_changed(self, text: str) -> None:
        self.debounce_timer.stop()
        if not text.strip():
            self.results_table.set_results([])
            self.results_summary_label.setText("Type an invoice number to search...")
            return
        self.debounce_timer.start()

    def _on_enter_pressed(self) -> None:
        """Trigger instant search immediately when user hits Enter, bypassing debounce timer."""
        self.debounce_timer.stop()
        self._trigger_search()

    def _trigger_search(self) -> None:
        query_text = self.search_input.text().strip()
        if not query_text:
            self.results_table.set_results([])
            self.results_summary_label.setText("Type an invoice number to search...")
            return

        mode = self.mode_combo.currentData()

        # Extension filter
        ext_filter: Optional[Set[str]] = None
        if self.btn_pdf.isChecked():
            ext_filter = {".pdf"}
        elif self.btn_excel.isChecked():
            ext_filter = {".xls", ".xlsx", ".xlsm"}

        self._latest_request_id += 1
        req_id = self._latest_request_id

        # Terminate previous search worker if still running
        if self.current_worker_thread and self.current_worker_thread.isRunning():
            self.current_worker_thread.quit()
            self.current_worker_thread.wait(500)

        thread = QThread(self)
        worker = SearchWorker(
            search_service=self.search_service,
            query=query_text,
            request_id=req_id,
            mode=mode,
            extension_filter=ext_filter,
            limit=250,
        )
        worker.moveToThread(thread)

        # Retain strong references on self to prevent premature Python garbage collection
        self.current_worker_thread = thread
        self.current_worker = worker

        thread.started.connect(worker.run)
        worker.results_ready.connect(self._on_results_ready)
        worker.search_failed.connect(self._on_search_failed)
        worker.results_ready.connect(lambda *args: thread.quit())
        worker.search_failed.connect(lambda *args: thread.quit())
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)

        thread.start()

    def _on_results_ready(self, req_id: int, results: List[SearchResult], elapsed_ms: float) -> None:
        if req_id != self._latest_request_id:
            # Obsolete query response discarded
            return
        self.results_table.set_results(results)
        total_idx = self.search_service.get_total_indexed()
        count = len(results)
        s = "s" if count != 1 else ""
        current_query = self.search_input.text().strip()
        if count == 0:
            self.results_summary_label.setText(
                f"No invoices found matching '{current_query}'. (Total indexed: {total_idx:,} files)"
            )
        else:
            self.results_summary_label.setText(
                f"Found {count} matching invoice{s} in {elapsed_ms:.1f} ms (Total indexed: {total_idx:,} files)"
            )

    def _on_search_failed(self, req_id: int, err_msg: str) -> None:
        if req_id != self._latest_request_id:
            return
        logger.error(f"Search request #{req_id} failed: {err_msg}")
        self.results_summary_label.setText(f"Search error: {err_msg}")

    def _copy_path_to_clipboard(self, path_str: str) -> None:
        QApplication.clipboard().setText(path_str)
        self._show_toast(f"Copied to clipboard: {path_str}")

    def _reveal_in_explorer(self, path_str: str) -> None:
        success, msg = FileAccessService.reveal_in_explorer(path_str)
        if success:
            self._show_toast("Revealed in Windows Explorer")
        else:
            self._show_toast(f"Error revealing: {msg}")

    def _open_file(self, path_str: str) -> None:
        success, msg = FileAccessService.open_file_with_default_app(path_str)
        if not success:
            self._show_toast(f"Error opening file: {msg}")

    def _show_toast(self, message: str) -> None:
        self.toast_label.setText(message)
        self.toast_label.setVisible(True)
        QTimer.singleShot(2500, lambda: self.toast_label.setVisible(False))
