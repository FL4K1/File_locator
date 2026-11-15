from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.application.database_maintenance_service import DatabaseMaintenanceService
from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.application.search_service import SearchService
from app.config.settings import AppSettings
from app.domain.models import ScanProgress, ScanRun
from app.infrastructure.logging.logger import get_logger

logger = get_logger("dashboard_view")


def create_stat_card(title: str, value: str, subtext: str = "") -> QFrame:
    card = QFrame()
    card.setObjectName("metricCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setSpacing(6)

    title_lbl = QLabel(title)
    title_lbl.setStyleSheet("color: #94a3b8; font-size: 13px; font-weight: 500;")

    val_lbl = QLabel(value)
    val_lbl.setObjectName("statValue")
    val_lbl.setStyleSheet("color: #f8fafc; font-size: 28px; font-weight: 700;")

    layout.addWidget(title_lbl)
    layout.addWidget(val_lbl)

    if subtext:
        sub_lbl = QLabel(subtext)
        sub_lbl.setStyleSheet("color: #64748b; font-size: 12px;")
        layout.addWidget(sub_lbl)

    return card


class DashboardView(QWidget):
    def __init__(
        self,
        search_service: SearchService,
        root_service: RootManagementService,
        indexing_service: IndexingService,
        maintenance_service: DatabaseMaintenanceService,
        settings: Optional[AppSettings] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.search_service = search_service
        self.root_service = root_service
        self.indexing_service = indexing_service
        self.maintenance_service = maintenance_service
        self.settings = settings or AppSettings()

        self._setup_ui()
        self.refresh_stats()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(20)

        # Header Title
        title_box = QVBoxLayout()
        title_label = QLabel("Indexing & System Health Dashboard")
        title_label.setObjectName("viewTitle")
        subtitle_label = QLabel("Real-time telemetry, scanner progress, and database diagnostics")
        subtitle_label.setObjectName("viewSubtitle")
        title_box.addWidget(title_label)
        title_box.addWidget(subtitle_label)
        layout.addLayout(title_box)

        # Stat cards grid
        self.grid_layout = QGridLayout()
        self.grid_layout.setSpacing(16)
        layout.addLayout(self.grid_layout)

        # Active Scan Progress Card
        self.scan_card = QFrame()
        self.scan_card.setObjectName("cardFrame")
        scan_card_layout = QVBoxLayout(self.scan_card)
        scan_card_layout.setContentsMargins(16, 16, 16, 16)
        scan_card_layout.setSpacing(10)

        scan_title = QLabel("Scanner Status")
        scan_title.setStyleSheet("font-size: 16px; font-weight: 600; color: #f8fafc;")
        self.scan_status_label = QLabel("Scanner is idle.")
        self.scan_status_label.setStyleSheet("color: #94a3b8;")

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # indeterminate during discovery
        self.progress_bar.setVisible(False)
        self.progress_bar.setStyleSheet(
            """
            QProgressBar {
                border: 1px solid #334155;
                border-radius: 6px;
                text-align: center;
                height: 14px;
                background-color: #0f172a;
            }
            QProgressBar::chunk {
                background-color: #3b82f6;
                border-radius: 5px;
            }
            """
        )

        scan_card_layout.addWidget(scan_title)
        scan_card_layout.addWidget(self.scan_status_label)
        scan_card_layout.addWidget(self.progress_bar)
        layout.addWidget(self.scan_card)

        # Maintenance Card
        maint_card = QFrame()
        maint_card.setObjectName("cardFrame")
        maint_layout = QVBoxLayout(maint_card)
        maint_layout.setContentsMargins(16, 16, 16, 16)
        maint_layout.setSpacing(12)

        maint_title = QLabel("Database Maintenance & Durability")
        maint_title.setStyleSheet("font-size: 16px; font-weight: 600; color: #f8fafc;")
        maint_layout.addWidget(maint_title)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.btn_integrity = QPushButton("Check Database Integrity")
        self.btn_integrity.setProperty("actionBtn", "true")
        self.btn_integrity.setCursor(Qt.PointingHandCursor)
        self.btn_integrity.clicked.connect(self._run_integrity_check)

        self.btn_backup = QPushButton("Backup Index Database")
        self.btn_backup.setProperty("actionBtn", "true")
        self.btn_backup.setCursor(Qt.PointingHandCursor)
        self.btn_backup.clicked.connect(self._backup_database)

        self.btn_vacuum = QPushButton("Optimize & Checkpoint WAL")
        self.btn_vacuum.setProperty("actionBtn", "true")
        self.btn_vacuum.setCursor(Qt.PointingHandCursor)
        self.btn_vacuum.clicked.connect(self._run_vacuum)

        btn_row.addWidget(self.btn_integrity)
        btn_row.addWidget(self.btn_backup)
        btn_row.addWidget(self.btn_vacuum)
        btn_row.addStretch()

        maint_layout.addLayout(btn_row)
        layout.addWidget(maint_card)

        layout.addStretch()

    def update_scan_progress(self, prog: ScanProgress) -> None:
        if prog.is_complete:
            self.progress_bar.setVisible(False)
            self.scan_status_label.setText(
                f"Scan complete. Indexed {prog.files_indexed:,} files. (Errors: {prog.errors_count})"
            )
            self.refresh_stats()
        else:
            self.progress_bar.setVisible(True)
            self.scan_status_label.setText(
                f"Scanning: {prog.status_message} | Discovered: {prog.files_discovered:,} | Indexed: {prog.files_indexed:,}"
            )

    def refresh_stats(self) -> None:
        # Clear existing cards in grid
        for i in reversed(range(self.grid_layout.count())):
            item = self.grid_layout.itemAt(i)
            widget = item.widget()
            if widget:
                widget.setParent(None)

        stats = self.maintenance_service.get_storage_stats()
        total_files = stats["total_files"]
        total_roots = stats["total_roots"]
        db_size_mb = stats["db_size_mb"]

        c1 = create_stat_card("Total Invoices Indexed", f"{total_files:,}", "Ready for instant search")
        c2 = create_stat_card("Monitored Folders", f"{total_roots}", "Configured parent directories")
        c3 = create_stat_card("Database Size", f"{db_size_mb} MB", f"WAL Mode: {stats['wal_size_mb']} MB")
        c4 = create_stat_card(
            "Search Engine",
            "Active",
            "B-Tree + Parameterized Prefix/Substring",
        )

        self.grid_layout.addWidget(c1, 0, 0)
        self.grid_layout.addWidget(c2, 0, 1)
        self.grid_layout.addWidget(c3, 0, 2)
        self.grid_layout.addWidget(c4, 0, 3)

    def _run_integrity_check(self) -> None:
        ok, msg = self.maintenance_service.run_integrity_check()
        if ok:
            QMessageBox.information(self, "Integrity Check", "Database integrity verified: OK.\nAll indexes and tables are healthy.")
        else:
            QMessageBox.critical(self, "Integrity Check Failed", f"Database check reported an issue: {msg}")

    def _backup_database(self) -> None:
        default_name = f"invoice_index_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        dest, _ = QFileDialog.getSaveFileName(
            self,
            "Save Database Backup",
            str(self.settings.backups_dir / default_name),
            "SQLite Database (*.db)",
        )
        if not dest:
            return

        try:
            self.maintenance_service.backup_database(Path(dest))
            QMessageBox.information(self, "Backup Complete", f"Database successfully backed up to:\n{dest}")
        except Exception as e:
            QMessageBox.critical(self, "Backup Error", f"Failed to back up database: {e}")

    def _run_vacuum(self) -> None:
        try:
            self.maintenance_service.wal_checkpoint()
            self.maintenance_service.vacuum()
            self.refresh_stats()
            QMessageBox.information(
                self,
                "Optimization Complete",
                "WAL checkpoint and SQLite VACUUM completed successfully.\nDatabase pages reorganized.",
            )
        except Exception as e:
            QMessageBox.critical(self, "Optimization Error", f"Failed to optimize database: {e}")
