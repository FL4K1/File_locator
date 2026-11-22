from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QFont, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from app.application.database_maintenance_service import DatabaseMaintenanceService
from app.application.extraction_service import ExtractionService
from app.application.file_access_service import FileAccessService
from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.application.search_service import SearchService
from app.application.synchronization_service import SynchronizationService
from app.config.settings import AppSettings
from app.domain.models import ScanProgress, ScanRun
from app.infrastructure.logging.logger import get_logger
from app.ui.views.dashboard_view import DashboardView
from app.ui.views.extraction_view import ExtractionView
from app.ui.views.roots_view import RootsView
from app.ui.views.search_view import SearchView
from app.ui.views.settings_view import SettingsView

logger = get_logger("main_window")

DARK_STYLE = """
QMainWindow {
    background-color: #0b0f19;
}
QWidget {
    color: #f1f5f9;
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    font-size: 13px;
}
#sidebar {
    background-color: #0f172a;
    border-right: 1px solid #1e293b;
}
#appLogo {
    font-size: 17px;
    font-weight: 700;
    color: #38bdf8;
    padding: 8px 12px;
}
#navBtn {
    background-color: transparent;
    border: none;
    border-radius: 8px;
    color: #94a3b8;
    text-align: left;
    padding: 10px 16px;
    font-size: 14px;
    font-weight: 500;
}
#navBtn:hover {
    background-color: #1e293b;
    color: #f8fafc;
}
#navBtn:checked {
    background-color: #1e293b;
    color: #38bdf8;
    font-weight: 600;
}
#viewTitle {
    font-size: 24px;
    font-weight: 700;
    color: #f8fafc;
}
#viewSubtitle {
    font-size: 13px;
    color: #94a3b8;
}
#cardFrame {
    background-color: #111827;
    border: 1px solid #1f2937;
    border-radius: 12px;
}
#metricCard {
    background-color: #111827;
    border: 1px solid #1f2937;
    border-radius: 10px;
}
#searchInput {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 10px 14px;
    color: #f8fafc;
    font-size: 14px;
}
#searchInput:focus {
    border: 1px solid #38bdf8;
}
#modeCombo {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 8px 12px;
    color: #f8fafc;
}
QPushButton {
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 500;
}
#primaryBtn {
    background-color: #0284c7;
    border: none;
    color: white;
    padding: 8px 16px;
    font-weight: 600;
}
#primaryBtn:hover {
    background-color: #0369a1;
}
QPushButton[actionBtn="true"] {
    background-color: #1e293b;
    border: 1px solid #334155;
    color: #cbd5e1;
    font-size: 12px;
    padding: 4px 10px;
}
QPushButton[actionBtn="true"]:hover {
    background-color: #334155;
    color: #f8fafc;
}
QPushButton[actionBtn="danger"] {
    background-color: #450a0a;
    border: 1px solid #7f1d1d;
    color: #fca5a5;
    font-size: 12px;
    padding: 4px 10px;
}
QPushButton[actionBtn="danger"]:hover {
    background-color: #991b1b;
    color: white;
}
#toastLabel {
    background-color: #064e3b;
    border: 1px solid #059669;
    color: #6ee7b7;
    border-radius: 6px;
    padding: 4px 12px;
    font-weight: 600;
    font-size: 12px;
}
QTableWidget {
    background-color: #0b0f19;
    alternate-background-color: #111827;
    border: 1px solid #1f2937;
    border-radius: 8px;
    gridline-color: transparent;
    selection-background-color: #1e3a8a;
    selection-color: #ffffff;
}
QHeaderView::section {
    background-color: #0f172a;
    color: #94a3b8;
    padding: 8px 12px;
    border: none;
    border-bottom: 1px solid #1f2937;
    font-weight: 600;
    font-size: 12px;
}
QStatusBar {
    background-color: #0f172a;
    border-top: 1px solid #1e293b;
    color: #94a3b8;
}
"""


class MainWindow(QMainWindow):
    def __init__(
        self,
        search_service: SearchService,
        root_service: RootManagementService,
        indexing_service: IndexingService,
        sync_service: SynchronizationService,
        maintenance_service: DatabaseMaintenanceService,
        extraction_service: Optional[ExtractionService] = None,
        settings: Optional[AppSettings] = None,
    ):
        super().__init__()
        self.search_service = search_service
        self.root_service = root_service
        self.indexing_service = indexing_service
        self.sync_service = sync_service
        self.maintenance_service = maintenance_service
        self.settings = settings or AppSettings()
        self.extraction_service = extraction_service or ExtractionService(
            search_service=search_service, settings=self.settings
        )

        self.setWindowTitle("Invoice Locator - Enterprise Search & Indexing")
        self.resize(1180, 740)
        self.setStyleSheet(DARK_STYLE)

        self._setup_ui()
        self._setup_shortcuts()
        self._update_status_bar()

    def _setup_ui(self) -> None:
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Left Sidebar Navigation
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(12, 16, 12, 16)
        side_layout.setSpacing(8)

        logo = QLabel("Invoice Locator")
        logo.setObjectName("appLogo")
        side_layout.addWidget(logo)

        tagline = QLabel(" Enterprise Local Index")
        tagline.setStyleSheet("color: #64748b; font-size: 11px; margin-bottom: 12px;")
        side_layout.addWidget(tagline)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)

        self.btn_nav_search = QPushButton("  Search Invoices")
        self.btn_nav_search.setObjectName("navBtn")
        self.btn_nav_search.setCheckable(True)
        self.btn_nav_search.setChecked(True)
        self.nav_group.addButton(self.btn_nav_search, 0)
        side_layout.addWidget(self.btn_nav_search)

        self.btn_nav_extract = QPushButton("  Batch Extract")
        self.btn_nav_extract.setObjectName("navBtn")
        self.btn_nav_extract.setCheckable(True)
        self.nav_group.addButton(self.btn_nav_extract, 1)
        side_layout.addWidget(self.btn_nav_extract)

        self.btn_nav_roots = QPushButton("  Monitored Folders")
        self.btn_nav_roots.setObjectName("navBtn")
        self.btn_nav_roots.setCheckable(True)
        self.nav_group.addButton(self.btn_nav_roots, 2)
        side_layout.addWidget(self.btn_nav_roots)

        self.btn_nav_dash = QPushButton("  Dashboard & Health")
        self.btn_nav_dash.setObjectName("navBtn")
        self.btn_nav_dash.setCheckable(True)
        self.nav_group.addButton(self.btn_nav_dash, 3)
        side_layout.addWidget(self.btn_nav_dash)

        self.btn_nav_settings = QPushButton("  Settings")
        self.btn_nav_settings.setObjectName("navBtn")
        self.btn_nav_settings.setCheckable(True)
        self.nav_group.addButton(self.btn_nav_settings, 4)
        side_layout.addWidget(self.btn_nav_settings)

        side_layout.addStretch()

        ver_lbl = QLabel(f"v{self.settings.version} | Local-First")
        ver_lbl.setStyleSheet("color: #475569; font-size: 11px; padding: 4px 8px;")
        side_layout.addWidget(ver_lbl)

        main_layout.addWidget(sidebar)

        # Right Stacked Content
        self.stacked_widget = QStackedWidget()
        main_layout.addWidget(self.stacked_widget, stretch=1)

        # Instantiate views
        self.search_view = SearchView(self.search_service, self)
        self.extraction_view = ExtractionView(self.extraction_service, self)
        self.roots_view = RootsView(self.root_service, self.indexing_service, self.sync_service, self)
        self.dash_view = DashboardView(
            self.search_service,
            self.root_service,
            self.indexing_service,
            self.maintenance_service,
            self.settings,
            self,
        )
        self.settings_view = SettingsView(self.settings, self)

        self.stacked_widget.addWidget(self.search_view)
        self.stacked_widget.addWidget(self.extraction_view)
        self.stacked_widget.addWidget(self.roots_view)
        self.stacked_widget.addWidget(self.dash_view)
        self.stacked_widget.addWidget(self.settings_view)

        self.nav_group.idClicked.connect(self._on_nav_clicked)

        # Connect view signals
        self.roots_view.indexing_completed.connect(self._on_indexing_completed)
        self.roots_view.roots_changed.connect(self._update_status_bar)
        self.sync_service.on_reconciliation_finished = self._on_reconcile_finished

        # Status Bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_label = QLabel()
        self.status_bar.addWidget(self.status_label, stretch=1)

        # Periodic UI synchronization timer (every 2.5 seconds) to keep statuses synchronized
        from PySide6.QtCore import QTimer
        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(2500)
        self._sync_timer.timeout.connect(self._on_periodic_ui_refresh)
        self._sync_timer.start()

    def _setup_shortcuts(self) -> None:
        # Ctrl+F to focus search
        focus_action = QAction(self)
        focus_action.setShortcut(QKeySequence("Ctrl+F"))
        focus_action.triggered.connect(self._focus_search)
        self.addAction(focus_action)

    def _on_nav_clicked(self, view_id: int) -> None:
        self.stacked_widget.setCurrentIndex(view_id)
        if view_id == 0:
            self.search_view.focus_search_input()
        elif view_id == 3:
            self.dash_view.refresh_stats()

    def _focus_search(self) -> None:
        self.btn_nav_search.setChecked(True)
        self.stacked_widget.setCurrentIndex(0)
        self.search_view.focus_search_input()

    def _on_indexing_completed(self, scan_run: ScanRun) -> None:
        self.dash_view.refresh_stats()
        self._update_status_bar()

    def _on_reconcile_finished(self) -> None:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self._handle_reconcile_finished_ui)

    def _handle_reconcile_finished_ui(self) -> None:
        self.roots_view.refresh_roots()
        self.dash_view.refresh_stats()
        self._update_status_bar()

    def _on_periodic_ui_refresh(self) -> None:
        """Periodic sync to update root statuses and statistics without blocking UI interaction."""
        if not self.roots_view._active_workers:
            self.roots_view.refresh_roots()
        self._update_status_bar()

    def _update_status_bar(self) -> None:
        from app.domain.enums import SyncStatus
        total = self.search_service.get_total_indexed()
        roots = self.root_service.get_all_roots()
        roots_count = len(roots)

        statuses = {r.synchronization_status for r in roots if r.enabled}
        if SyncStatus.SYNCING.value in statuses:
            sync_desc = "Reconciling in Background..."
        elif SyncStatus.SYNC_PENDING.value in statuses:
            sync_desc = "Verification Pending"
        elif SyncStatus.NEEDS_RECONCILIATION.value in statuses:
            sync_desc = "Reconciliation Needed"
        elif SyncStatus.ERROR.value in statuses:
            sync_desc = "Sync Warning (Inaccessible Folder)"
        else:
            sync_desc = "Fully Verified (Live Watchdog Active)"

        self.status_label.setText(
            f"Ready | Indexed Invoices: {total:,} | Monitored Folders: {roots_count} | Sync State: {sync_desc}"
        )

    def closeEvent(self, event) -> None:
        logger.info("Application closing - stopping background sync and workers...")
        if hasattr(self, "_sync_timer") and self._sync_timer.isActive():
            self._sync_timer.stop()
        if hasattr(self, "extraction_view"):
            self.extraction_view.stop_worker()
        self.roots_view.stop_all_workers()
        self.sync_service.stop()
        super().closeEvent(event)
