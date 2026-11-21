from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.application.synchronization_service import SynchronizationService
from app.domain.models import RootDirectory, ScanProgress, ScanRun
from app.infrastructure.logging.logger import get_logger
from app.workers.indexing_worker import IndexingWorker

logger = get_logger("roots_view")


class RootsView(QWidget):
    indexing_started = Signal(int)  # root_id
    indexing_completed = Signal(object)  # ScanRun
    roots_changed = Signal()

    def __init__(
        self,
        root_service: RootManagementService,
        indexing_service: IndexingService,
        sync_service: SynchronizationService,
        parent=None,
    ):
        super().__init__(parent)
        self.root_service = root_service
        self.indexing_service = indexing_service
        self.sync_service = sync_service
        # Persistent storage for in-flight worker threads to prevent premature Python GC
        self._active_workers: Dict[int, Tuple[QThread, IndexingWorker]] = {}
        # Guard flag to prevent re-entrant refresh during signal handling
        self._refreshing = False
        self._setup_ui()
        self.refresh_roots()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        # Header Title & Add Button
        header_layout = QHBoxLayout()
        title_box = QVBoxLayout()
        title_label = QLabel("Monitored Directories")
        title_label.setObjectName("viewTitle")
        subtitle_label = QLabel("Configure parent folders containing invoice documents")
        subtitle_label.setObjectName("viewSubtitle")
        title_box.addWidget(title_label)
        title_box.addWidget(subtitle_label)
        header_layout.addLayout(title_box)
        header_layout.addStretch()

        self.btn_add_root = QPushButton("+ Add Monitored Folder")
        self.btn_add_root.setObjectName("primaryBtn")
        self.btn_add_root.setCursor(Qt.PointingHandCursor)
        self.btn_add_root.clicked.connect(self._on_add_root_clicked)
        header_layout.addWidget(self.btn_add_root)

        layout.addLayout(header_layout)

        # Roots Table
        self.roots_table = QTableWidget()
        headers = ["ID", "Name", "Absolute Path", "Filesystem", "Status", "Last Scanned", "Actions"]
        self.roots_table.setColumnCount(len(headers))
        self.roots_table.setHorizontalHeaderLabels(headers)
        self.roots_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.roots_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.roots_table.verticalHeader().setVisible(False)
        self.roots_table.setShowGrid(False)

        header = self.roots_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)

        layout.addWidget(self.roots_table, stretch=1)

    def refresh_roots(self) -> None:
        # Prevent re-entrant calls that can cause duplicate signal connections / loops
        if self._refreshing:
            return
        self._refreshing = True
        try:
            self._do_refresh_roots()
        finally:
            self._refreshing = False

    def _do_refresh_roots(self) -> None:
        roots = self.root_service.get_all_roots()
        self.roots_table.setRowCount(len(roots))

        for row, root in enumerate(roots):
            is_active_scanning = root.id in self._active_workers

            # ID
            id_item = QTableWidgetItem(str(root.id))
            id_item.setTextAlignment(Qt.AlignCenter)
            self.roots_table.setItem(row, 0, id_item)

            # Name
            name_item = QTableWidgetItem(root.display_name)
            name_item.setToolTip(root.absolute_path)
            self.roots_table.setItem(row, 1, name_item)

            # Absolute Path
            path_item = QTableWidgetItem(root.absolute_path)
            self.roots_table.setItem(row, 2, path_item)

            # Filesystem
            fs_info = f"{root.filesystem_type} ({root.volume_identity or 'Local'})"
            fs_item = QTableWidgetItem(fs_info)
            self.roots_table.setItem(row, 3, fs_item)

            # Status
            status_text = "INDEXING..." if is_active_scanning else root.synchronization_status
            status_item = QTableWidgetItem(status_text)
            status_item.setTextAlignment(Qt.AlignCenter)
            self.roots_table.setItem(row, 4, status_item)

            # Last Scanned
            last_scan = root.last_successful_scan or "Never"
            if last_scan != "Never":
                last_scan = last_scan.replace("T", " ")[:19]
            scan_item = QTableWidgetItem(last_scan)
            scan_item.setTextAlignment(Qt.AlignCenter)
            self.roots_table.setItem(row, 5, scan_item)

            # Actions
            actions_widget = QWidget()
            act_layout = QHBoxLayout(actions_widget)
            act_layout.setContentsMargins(4, 2, 4, 2)
            act_layout.setSpacing(6)

            scan_btn_label = "Indexing..." if is_active_scanning else "Index Now"
            scan_btn = QPushButton(scan_btn_label)
            scan_btn.setProperty("actionBtn", "true")
            scan_btn.setCursor(Qt.PointingHandCursor)
            if is_active_scanning or not root.enabled:
                scan_btn.setEnabled(False)
            scan_btn.clicked.connect(lambda checked=False, rid=root.id: self._trigger_index(rid))

            enable_btn = QPushButton("Disable" if root.enabled else "Enable")
            enable_btn.setProperty("actionBtn", "true")
            enable_btn.setCursor(Qt.PointingHandCursor)
            if is_active_scanning:
                enable_btn.setEnabled(False)
            enable_btn.clicked.connect(
                lambda checked=False, rid=root.id, cur=root.enabled: self._toggle_enabled(rid, not cur)
            )

            remove_btn = QPushButton("Remove")
            remove_btn.setProperty("actionBtn", "danger")
            remove_btn.setCursor(Qt.PointingHandCursor)
            if is_active_scanning:
                remove_btn.setEnabled(False)
            remove_btn.clicked.connect(lambda checked=False, rid=root.id: self._remove_root(rid))

            act_layout.addWidget(scan_btn)
            act_layout.addWidget(enable_btn)
            act_layout.addWidget(remove_btn)
            act_layout.addStretch()

            self.roots_table.setCellWidget(row, 6, actions_widget)

    def _on_add_root_clicked(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Invoice Parent Directory")
        if not folder:
            return

        try:
            root = self.root_service.add_root(folder)
            self.sync_service.watch_root(root.id, root.absolute_path)
            self.refresh_roots()
            self.roots_changed.emit()

            # Ask user if they wish to index immediately
            reply = QMessageBox.question(
                self,
                "Index Directory?",
                f"Folder '{root.display_name}' added.\n\nWould you like to start indexing its invoices now?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if reply == QMessageBox.Yes and root.id is not None:
                self._trigger_index(root.id)
        except Exception as e:
            QMessageBox.critical(self, "Failed to Add Folder", str(e))

    def _trigger_index(self, root_id: Optional[int]) -> None:
        if root_id is None:
            return

        if root_id in self._active_workers:
            logger.info(f"Indexing already in progress for root #{root_id}.")
            return

        logger.info(f"Initiating background indexing thread for root #{root_id}...")
        self.indexing_started.emit(root_id)

        thread = QThread(self)
        worker = IndexingWorker(self.indexing_service, root_id)
        worker.moveToThread(thread)
        self._active_workers[root_id] = (thread, worker)

        thread.started.connect(worker.run)

        # Use Qt.QueuedConnection explicitly to ensure signals are delivered
        # on the main thread's event loop, not the worker thread
        worker.completed.connect(self._on_worker_completed, Qt.QueuedConnection)
        worker.failed.connect(self._on_worker_failed, Qt.QueuedConnection)

        # Use QueuedConnection for thread.quit() too — the worker emits from
        # the worker thread, and QThread.quit() must be called from the main thread
        # to avoid race with signal delivery
        worker.completed.connect(lambda *args, t=thread: t.quit(), Qt.QueuedConnection)
        worker.failed.connect(lambda *args, t=thread: t.quit(), Qt.QueuedConnection)

        # Cleanup AFTER thread is fully finished, via QueuedConnection to main thread
        thread.finished.connect(
            lambda rid=root_id: self._cleanup_worker(rid),
            Qt.QueuedConnection,
        )

        thread.start()
        self.refresh_roots()

    def _on_worker_completed(self, root_id: int, scan_run: ScanRun) -> None:
        logger.info(f"Worker finished scan for root #{root_id}: {scan_run.files_discovered} files discovered")
        self.indexing_completed.emit(scan_run)
        self.roots_changed.emit()

    def _on_worker_failed(self, root_id: int, err_msg: str) -> None:
        logger.warning(f"Worker scan failed for root #{root_id}: {err_msg}")
        self.roots_changed.emit()
        QMessageBox.warning(self, "Indexing Notice", f"Scan ended with notice: {err_msg}")

    def _cleanup_worker(self, root_id: int) -> None:
        logger.debug(f"Cleaning up worker thread for root #{root_id}")
        entry = self._active_workers.pop(root_id, None)
        if entry:
            thread, worker = entry
            # Schedule C++ object deletion safely via the event loop
            worker.deleteLater()
            thread.deleteLater()
        self.refresh_roots()

    def stop_all_workers(self) -> None:
        """Gracefully terminate all in-flight indexing threads during window shutdown."""
        if not self._active_workers:
            return
        logger.info(f"Stopping {len(self._active_workers)} active indexing worker(s)...")
        self.indexing_service.cancel_scan()
        for root_id, (thread, worker) in list(self._active_workers.items()):
            if thread.isRunning():
                thread.quit()
                thread.wait(2000)
        self._active_workers.clear()

    def _toggle_enabled(self, root_id: Optional[int], new_state: bool) -> None:
        if root_id is None:
            return
        if root_id in self._active_workers:
            QMessageBox.information(self, "Indexing Active", "Cannot toggle directory while indexing is active.")
            return
        self.root_service.toggle_root_enabled(root_id, new_state)
        self.sync_service.sync_active_watches()
        self.refresh_roots()
        self.roots_changed.emit()

    def _remove_root(self, root_id: Optional[int]) -> None:
        if root_id is None:
            return

        if root_id in self._active_workers:
            QMessageBox.information(
                self,
                "Scan in Progress",
                "This folder is currently being indexed. Please wait for the scan to finish before removing it.",
            )
            return

        reply = QMessageBox.question(
            self,
            "Confirm Removal",
            "Are you sure you want to remove this root from Invoice Locator?\n\n"
            "This will clear indexed references from the local database.\n"
            "(Original invoice documents will NEVER be touched or modified.)",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.sync_service.unwatch_root(root_id)
            self.root_service.remove_root(root_id)
            self.refresh_roots()
            self.roots_changed.emit()
