from typing import Callable, List, Optional

from PySide6.QtCore import Qt, Signal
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
from app.workers.indexing_worker import run_indexing_task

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
        roots = self.root_service.get_all_roots()
        self.roots_table.setRowCount(len(roots))

        for row, root in enumerate(roots):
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
            status_item = QTableWidgetItem(root.synchronization_status)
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

            scan_btn = QPushButton("Index Now")
            scan_btn.setProperty("actionBtn", "true")
            scan_btn.setCursor(Qt.PointingHandCursor)
            scan_btn.clicked.connect(lambda checked=False, rid=root.id: self._trigger_index(rid))

            enable_btn = QPushButton("Disable" if root.enabled else "Enable")
            enable_btn.setProperty("actionBtn", "true")
            enable_btn.setCursor(Qt.PointingHandCursor)
            enable_btn.clicked.connect(
                lambda checked=False, rid=root.id, cur=root.enabled: self._toggle_enabled(rid, not cur)
            )

            remove_btn = QPushButton("Remove")
            remove_btn.setProperty("actionBtn", "danger")
            remove_btn.setCursor(Qt.PointingHandCursor)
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

        self.indexing_started.emit(root_id)

        def _on_completed(scan_run: ScanRun):
            self.refresh_roots()
            self.indexing_completed.emit(scan_run)
            self.roots_changed.emit()

        def _on_failed(err_msg: str):
            self.refresh_roots()
            QMessageBox.warning(self, "Indexing Notice", f"Scan ended with notice: {err_msg}")

        run_indexing_task(
            indexing_service=self.indexing_service,
            root_id=root_id,
            on_completed=_on_completed,
            on_failed=_on_failed,
        )
        self.refresh_roots()

    def _toggle_enabled(self, root_id: Optional[int], new_state: bool) -> None:
        if root_id is None:
            return
        self.root_service.toggle_root_enabled(root_id, new_state)
        self.sync_service.sync_active_watches()
        self.refresh_roots()
        self.roots_changed.emit()

    def _remove_root(self, root_id: Optional[int]) -> None:
        if root_id is None:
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
