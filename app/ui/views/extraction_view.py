import os
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from app.application.extraction_service import ExtractionService
from app.application.file_access_service import FileAccessService
from app.domain.enums import ConflictStrategy
from app.domain.models import ExtractionJobResult
from app.infrastructure.logging.logger import get_logger
from app.workers.extraction_worker import ExtractionWorker

logger = get_logger("extraction_view")


class ExtractionView(QWidget):
    """
    Dedicated view for batch invoice extraction from Excel manifests.
    """

    extraction_completed = Signal(object)  # ExtractionJobResult

    def __init__(self, extraction_service: ExtractionService, parent=None):
        super().__init__(parent)
        self.extraction_service = extraction_service
        self._current_thread: Optional[QThread] = None
        self._current_worker: Optional[ExtractionWorker] = None
        self._last_result: Optional[ExtractionJobResult] = None

        self._setup_ui()

    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(16)

        # Header Title
        title_label = QLabel("Batch Invoice Extraction")
        title_label.setObjectName("viewTitle")
        subtitle_label = QLabel(
            "Upload an Excel manifest to automatically locate, match, and copy invoice files to a destination folder."
        )
        subtitle_label.setObjectName("viewSubtitle")
        main_layout.addWidget(title_label)
        main_layout.addWidget(subtitle_label)

        # Setup Form Card
        form_card = QFrame()
        form_card.setObjectName("cardFrame")
        card_layout = QVBoxLayout(form_card)
        card_layout.setContentsMargins(20, 20, 20, 20)
        card_layout.setSpacing(14)

        # 1. Input Excel Path Row
        lbl_excel = QLabel("Input Excel Manifest (.xlsx):")
        lbl_excel.setStyleSheet("font-weight: 600; color: #cbd5e1;")
        card_layout.addWidget(lbl_excel)

        excel_row = QHBoxLayout()
        excel_row.setSpacing(10)
        self.input_excel_edit = QLineEdit()
        self.input_excel_edit.setObjectName("searchInput")
        self.input_excel_edit.setPlaceholderText("Select Excel file containing invoice names...")
        self.input_excel_edit.textChanged.connect(self._validate_inputs)
        excel_row.addWidget(self.input_excel_edit, stretch=1)

        self.btn_browse_excel = QPushButton("Browse File...")
        self.btn_browse_excel.setProperty("actionBtn", "true")
        self.btn_browse_excel.setCursor(Qt.PointingHandCursor)
        self.btn_browse_excel.clicked.connect(self._on_browse_excel)
        excel_row.addWidget(self.btn_browse_excel)
        card_layout.addLayout(excel_row)

        # 2. Target Directory Row
        lbl_target = QLabel("Target Destination Directory:")
        lbl_target.setStyleSheet("font-weight: 600; color: #cbd5e1;")
        card_layout.addWidget(lbl_target)

        target_row = QHBoxLayout()
        target_row.setSpacing(10)
        self.target_dir_edit = QLineEdit()
        self.target_dir_edit.setObjectName("searchInput")
        self.target_dir_edit.setPlaceholderText("Select folder where matched invoices should be copied...")
        self.target_dir_edit.textChanged.connect(self._validate_inputs)
        target_row.addWidget(self.target_dir_edit, stretch=1)

        self.btn_browse_target = QPushButton("Browse Folder...")
        self.btn_browse_target.setProperty("actionBtn", "true")
        self.btn_browse_target.setCursor(Qt.PointingHandCursor)
        self.btn_browse_target.clicked.connect(self._on_browse_target)
        target_row.addWidget(self.btn_browse_target)
        card_layout.addLayout(target_row)

        # 3. Duplicate Handling Strategy
        lbl_strategy = QLabel("Filename Conflict Strategy:")
        lbl_strategy.setStyleSheet("font-weight: 600; color: #cbd5e1; margin-top: 4px;")
        card_layout.addWidget(lbl_strategy)

        strategy_row = QHBoxLayout()
        strategy_row.setSpacing(16)
        self.strategy_group = QButtonGroup(self)

        self.radio_rename = QRadioButton("Rename duplicates (e.g. invoice (1).pdf)")
        self.radio_rename.setChecked(True)
        self.strategy_group.addButton(self.radio_rename, 0)
        strategy_row.addWidget(self.radio_rename)

        self.radio_skip = QRadioButton("Skip duplicates")
        self.strategy_group.addButton(self.radio_skip, 1)
        strategy_row.addWidget(self.radio_skip)

        self.radio_overwrite = QRadioButton("Overwrite existing files")
        self.strategy_group.addButton(self.radio_overwrite, 2)
        strategy_row.addWidget(self.radio_overwrite)

        strategy_row.addStretch()
        card_layout.addLayout(strategy_row)

        # 4. Action Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        self.btn_start = QPushButton("🚀 Start Batch Extraction")
        self.btn_start.setObjectName("primaryBtn")
        self.btn_start.setCursor(Qt.PointingHandCursor)
        self.btn_start.setEnabled(False)
        self.btn_start.clicked.connect(self._start_extraction)
        btn_row.addWidget(self.btn_start)

        self.btn_cancel = QPushButton("⏹ Cancel")
        self.btn_cancel.setProperty("actionBtn", "danger")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self._cancel_extraction)
        btn_row.addWidget(self.btn_cancel)

        btn_row.addStretch()
        card_layout.addLayout(btn_row)

        main_layout.addWidget(form_card)

        # Progress Section (Frame)
        self.progress_frame = QFrame()
        self.progress_frame.setObjectName("cardFrame")
        self.progress_frame.setVisible(False)
        prog_layout = QVBoxLayout(self.progress_frame)
        prog_layout.setContentsMargins(16, 16, 16, 16)
        prog_layout.setSpacing(8)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setStyleSheet(
            """
            QProgressBar {
                border: 1px solid #334155;
                border-radius: 6px;
                background-color: #1e293b;
                text-align: center;
                color: #f8fafc;
                font-weight: 600;
                height: 20px;
            }
            QProgressBar::chunk {
                background-color: #0284c7;
                border-radius: 5px;
            }
            """
        )
        prog_layout.addWidget(self.progress_bar)

        self.progress_label = QLabel("Initializing extraction...")
        self.progress_label.setStyleSheet("color: #38bdf8; font-weight: 500;")
        prog_layout.addWidget(self.progress_label)

        main_layout.addWidget(self.progress_frame)

        # Summary Card (Frame)
        self.summary_frame = QFrame()
        self.summary_frame.setObjectName("cardFrame")
        self.summary_frame.setVisible(False)
        sum_layout = QVBoxLayout(self.summary_frame)
        sum_layout.setContentsMargins(20, 20, 20, 20)
        sum_layout.setSpacing(14)

        sum_title = QLabel("Extraction Job Summary")
        sum_title.setStyleSheet("font-size: 16px; font-weight: 700; color: #f8fafc;")
        sum_layout.addWidget(sum_title)

        # Grid of metric cards
        self.metrics_grid = QGridLayout()
        self.metrics_grid.setSpacing(12)

        self.lbl_metric_rows = self._create_metric_card("Total Rows", "0", "#38bdf8")
        self.lbl_metric_found = self._create_metric_card("Found & Copied", "0", "#22c55e")
        self.lbl_metric_partial = self._create_metric_card("Partial Matches", "0", "#f59e0b")
        self.lbl_metric_notfound = self._create_metric_card("Not Found", "0", "#ef4444")
        self.lbl_metric_copied = self._create_metric_card("Files Copied", "0", "#38bdf8")
        self.lbl_metric_time = self._create_metric_card("Processing Time", "0.0s", "#94a3b8")

        self.metrics_grid.addWidget(self.lbl_metric_rows[0], 0, 0)
        self.metrics_grid.addWidget(self.lbl_metric_found[0], 0, 1)
        self.metrics_grid.addWidget(self.lbl_metric_partial[0], 0, 2)
        self.metrics_grid.addWidget(self.lbl_metric_notfound[0], 1, 0)
        self.metrics_grid.addWidget(self.lbl_metric_copied[0], 1, 1)
        self.metrics_grid.addWidget(self.lbl_metric_time[0], 1, 2)

        sum_layout.addLayout(self.metrics_grid)

        # Summary Actions
        summary_btn_row = QHBoxLayout()
        summary_btn_row.setSpacing(12)

        self.btn_open_excel = QPushButton("📄 Open Updated Excel Report")
        self.btn_open_excel.setObjectName("primaryBtn")
        self.btn_open_excel.setCursor(Qt.PointingHandCursor)
        self.btn_open_excel.clicked.connect(self._open_result_excel)
        summary_btn_row.addWidget(self.btn_open_excel)

        self.btn_open_folder = QPushButton("📁 Open Destination Folder")
        self.btn_open_folder.setProperty("actionBtn", "true")
        self.btn_open_folder.setCursor(Qt.PointingHandCursor)
        self.btn_open_folder.clicked.connect(self._open_target_folder)
        summary_btn_row.addWidget(self.btn_open_folder)

        summary_btn_row.addStretch()
        sum_layout.addLayout(summary_btn_row)

        main_layout.addWidget(self.summary_frame)
        main_layout.addStretch()

    def _create_metric_card(self, title: str, initial_value: str, value_color: str):
        card = QFrame()
        card.setObjectName("metricCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)

        t_lbl = QLabel(title)
        t_lbl.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: 500;")
        layout.addWidget(t_lbl)

        v_lbl = QLabel(initial_value)
        v_lbl.setStyleSheet(f"color: {value_color}; font-size: 18px; font-weight: 700;")
        layout.addWidget(v_lbl)

        return card, v_lbl

    def _validate_inputs(self) -> None:
        excel_path = self.input_excel_edit.text().strip()
        target_path = self.target_dir_edit.text().strip()

        is_valid = bool(excel_path and os.path.isfile(excel_path) and target_path)
        if self._current_thread and self._current_thread.isRunning():
            self.btn_start.setEnabled(False)
        else:
            self.btn_start.setEnabled(is_valid)

    def _on_browse_excel(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Invoice Excel Manifest",
            "",
            "Excel Files (*.xlsx);;All Files (*.*)",
        )
        if path:
            self.input_excel_edit.setText(path)
            self._validate_inputs()

    def _on_browse_target(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Target Destination Folder")
        if folder:
            self.target_dir_edit.setText(folder)
            self._validate_inputs()

    def _get_selected_conflict_strategy(self) -> ConflictStrategy:
        if self.radio_skip.isChecked():
            return ConflictStrategy.SKIP
        elif self.radio_overwrite.isChecked():
            return ConflictStrategy.OVERWRITE
        return ConflictStrategy.RENAME

    def _start_extraction(self) -> None:
        excel_path = self.input_excel_edit.text().strip()
        target_dir = self.target_dir_edit.text().strip()

        if not os.path.isfile(excel_path):
            QMessageBox.warning(self, "Invalid Manifest", f"The input Excel file does not exist:\n{excel_path}")
            return

        strategy = self._get_selected_conflict_strategy()

        # Update UI Controls state
        self.btn_start.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.btn_browse_excel.setEnabled(False)
        self.btn_browse_target.setEnabled(False)
        self.summary_frame.setVisible(False)
        self.progress_frame.setVisible(True)
        self.progress_bar.setValue(0)
        self.progress_label.setText("Reading Excel manifest...")

        # Setup Thread and Worker
        thread = QThread(self)
        worker = ExtractionWorker(
            extraction_service=self.extraction_service,
            input_excel_path=excel_path,
            target_folder=target_dir,
            conflict_strategy=strategy,
        )
        worker.moveToThread(thread)

        self._current_thread = thread
        self._current_worker = worker

        thread.started.connect(worker.run)
        worker.progress.connect(self._on_worker_progress, Qt.QueuedConnection)
        worker.completed.connect(self._on_worker_completed, Qt.QueuedConnection)
        worker.failed.connect(self._on_worker_failed, Qt.QueuedConnection)

        # Clean thread quit and deleteLater
        worker.completed.connect(lambda *args: thread.quit(), Qt.QueuedConnection)
        worker.failed.connect(lambda *args: thread.quit(), Qt.QueuedConnection)
        thread.finished.connect(self._cleanup_worker, Qt.QueuedConnection)

        thread.start()

    def _cancel_extraction(self) -> None:
        if self._current_worker:
            self.btn_cancel.setEnabled(False)
            self.progress_label.setText("Cancelling extraction... please wait.")
            self._current_worker.cancel()

    def _on_worker_progress(self, current_row: int, total_rows: int, status_msg: str) -> None:
        if total_rows > 0:
            pct = int((current_row / total_rows) * 100)
            self.progress_bar.setValue(pct)
        self.progress_label.setText(status_msg)

    def _on_worker_completed(self, job_result: ExtractionJobResult) -> None:
        self._last_result = job_result
        self.progress_bar.setValue(100)
        self.progress_label.setText("Extraction completed successfully!")

        # Populate summary card
        self.lbl_metric_rows[1].setText(str(job_result.total_rows))
        self.lbl_metric_found[1].setText(str(job_result.rows_found))
        self.lbl_metric_partial[1].setText(str(job_result.rows_partial))
        self.lbl_metric_notfound[1].setText(str(job_result.rows_not_found))
        self.lbl_metric_copied[1].setText(str(job_result.total_files_copied))
        self.lbl_metric_time[1].setText(f"{job_result.elapsed_seconds:.2f}s")

        self.summary_frame.setVisible(True)
        self.extraction_completed.emit(job_result)

        QMessageBox.information(
            self,
            "Extraction Complete",
            f"Batch extraction finished!\n\n"
            f"• Processed Rows: {job_result.total_rows}\n"
            f"• Files Copied: {job_result.total_files_copied}\n"
            f"• Updated Excel Report saved to:\n{job_result.output_excel_path}",
        )

    def _on_worker_failed(self, error_msg: str) -> None:
        self.progress_label.setText(f"Extraction halted: {error_msg}")
        QMessageBox.critical(self, "Extraction Error", f"Extraction failed with error:\n\n{error_msg}")

    def _cleanup_worker(self) -> None:
        if self._current_worker:
            self._current_worker.deleteLater()
            self._current_worker = None
        if self._current_thread:
            self._current_thread.deleteLater()
            self._current_thread = None

        self.btn_start.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.btn_browse_excel.setEnabled(True)
        self.btn_browse_target.setEnabled(True)
        self._validate_inputs()

    def _open_result_excel(self) -> None:
        if not self._last_result or not self._last_result.output_excel_path:
            return
        success, msg = FileAccessService.open_file_with_default_app(self._last_result.output_excel_path)
        if not success:
            QMessageBox.warning(self, "Open File Notice", f"Could not launch Excel file:\n{msg}")

    def _open_target_folder(self) -> None:
        if not self._last_result or not self._last_result.target_folder:
            return
        target = self._last_result.target_folder
        try:
            if sys.platform == "win32":
                os.startfile(target)
            else:
                import subprocess
                subprocess.Popen(["xdg-open", target])
        except Exception as e:
            QMessageBox.warning(self, "Open Folder Notice", f"Could not open directory:\n{e}")

    def stop_worker(self) -> None:
        """Stops in-flight worker on window shutdown."""
        if self._current_worker:
            self._current_worker.cancel()
        if self._current_thread and self._current_thread.isRunning():
            self._current_thread.quit()
            self._current_thread.wait(2000)
