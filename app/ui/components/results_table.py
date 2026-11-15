from datetime import datetime
from typing import Callable, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from app.domain.enums import MatchType
from app.domain.models import SearchResult


def format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    else:
        return f"{size_bytes / (1024 * 1024):.2f} MB"


def format_mtime(mtime_ns: int) -> str:
    if mtime_ns <= 0:
        return "-"
    try:
        dt = datetime.fromtimestamp(mtime_ns / 1e9)
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return "-"


class ResultsTable(QTableWidget):
    copy_path_requested = Signal(str)
    reveal_requested = Signal(str)
    open_file_requested = Signal(str)

    COL_MATCH_TYPE = 0
    COL_STATUS = 1
    COL_DOC_TYPE = 2
    COL_FILENAME = 3
    COL_PATH = 4
    COL_SIZE = 5
    COL_MODIFIED = 6
    COL_ACTIONS = 7

    def __init__(self, parent=None):
        super().__init__(parent)
        self.results: List[SearchResult] = []
        self._setup_ui()

    def _setup_ui(self) -> None:
        headers = ["Match", "Status", "Type", "Filename", "Relative Path", "Size", "Modified", "Actions"]
        self.setColumnCount(len(headers))
        self.setHorizontalHeaderLabels(headers)
        self.setSelectionBehavior(QTableWidget.SelectRows)
        self.setSelectionMode(QTableWidget.SingleSelection)
        self.setAlternatingRowColors(True)
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.verticalHeader().setVisible(False)
        self.setShowGrid(False)

        # Header resizing
        header = self.horizontalHeader()
        header.setSectionResizeMode(self.COL_MATCH_TYPE, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(self.COL_STATUS, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(self.COL_DOC_TYPE, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(self.COL_FILENAME, QHeaderView.Interactive)
        header.setSectionResizeMode(self.COL_PATH, QHeaderView.Stretch)
        header.setSectionResizeMode(self.COL_SIZE, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(self.COL_MODIFIED, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(self.COL_ACTIONS, QHeaderView.ResizeToContents)

        self.setColumnWidth(self.COL_FILENAME, 240)

        # Double click to reveal
        self.doubleClicked.connect(self._on_double_click)

        # Context menu
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

    def set_results(self, results: List[SearchResult]) -> None:
        self.results = results
        self.setRowCount(len(results))

        for row, res in enumerate(results):
            # 1. Match type badge
            match_text = {
                MatchType.EXACT_FILENAME: "Exact File",
                MatchType.EXACT_STEM: "Exact Stem",
                MatchType.PREFIX: "Prefix",
                MatchType.CONTAINS: "Contains",
            }.get(res.match_type, "Match")

            match_item = QTableWidgetItem(match_text)
            match_item.setTextAlignment(Qt.AlignCenter)
            if res.match_type in (MatchType.EXACT_FILENAME, MatchType.EXACT_STEM):
                match_item.setForeground(QColor("#22c55e"))  # Emerald green
                f = match_item.font()
                f.setBold(True)
                match_item.setFont(f)
            else:
                match_item.setForeground(QColor("#94a3b8"))  # Muted slate
            self.setItem(row, self.COL_MATCH_TYPE, match_item)

            # 2. Status badge
            if res.is_verified:
                status_text = "Verified"
                status_color = QColor("#22c55e")
            elif res.is_stale:
                status_text = "Pending Sync"
                status_color = QColor("#f59e0b")
            else:
                status_text = "Missing"
                status_color = QColor("#ef4444")

            status_item = QTableWidgetItem(status_text)
            status_item.setTextAlignment(Qt.AlignCenter)
            sf = status_item.font()
            sf.setBold(True)
            status_item.setFont(sf)
            status_item.setForeground(status_color)
            self.setItem(row, self.COL_STATUS, status_item)

            # 3. Document type badge
            type_item = QTableWidgetItem(res.display_extension)
            type_item.setTextAlignment(Qt.AlignCenter)
            tf = type_item.font()
            tf.setBold(True)
            type_item.setFont(tf)
            if res.is_pdf:
                type_item.setForeground(QColor("#ef4444"))  # Red
            else:
                type_item.setForeground(QColor("#10b981"))  # Green
            self.setItem(row, self.COL_DOC_TYPE, type_item)

            # 3. Filename
            file_item = QTableWidgetItem(res.filename)
            file_item.setToolTip(res.absolute_path)
            self.setItem(row, self.COL_FILENAME, file_item)

            # 4. Relative Path
            path_item = QTableWidgetItem(res.relative_path)
            path_item.setToolTip(res.absolute_path)
            path_item.setForeground(QColor("#94a3b8"))
            self.setItem(row, self.COL_PATH, path_item)

            # 5. Size
            size_item = QTableWidgetItem(format_size(res.file_size))
            size_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.setItem(row, self.COL_SIZE, size_item)

            # 6. Modified
            mod_item = QTableWidgetItem(format_mtime(res.modified_at_ns))
            mod_item.setTextAlignment(Qt.AlignCenter)
            self.setItem(row, self.COL_MODIFIED, mod_item)

            # 7. Action buttons
            actions_widget = QWidget()
            layout = QHBoxLayout(actions_widget)
            layout.setContentsMargins(4, 2, 4, 2)
            layout.setSpacing(6)

            copy_btn = QPushButton("Copy Path")
            copy_btn.setProperty("actionBtn", "true")
            copy_btn.setCursor(Qt.PointingHandCursor)
            copy_btn.clicked.connect(lambda checked=False, p=res.absolute_path: self.copy_path_requested.emit(p))

            reveal_btn = QPushButton("Reveal")
            reveal_btn.setProperty("actionBtn", "true")
            reveal_btn.setCursor(Qt.PointingHandCursor)
            reveal_btn.clicked.connect(lambda checked=False, p=res.absolute_path: self.reveal_requested.emit(p))

            open_btn = QPushButton("Open")
            open_btn.setProperty("actionBtn", "true")
            open_btn.setCursor(Qt.PointingHandCursor)
            open_btn.clicked.connect(lambda checked=False, p=res.absolute_path: self.open_file_requested.emit(p))

            layout.addWidget(copy_btn)
            layout.addWidget(reveal_btn)
            layout.addWidget(open_btn)
            layout.addStretch()

            self.setCellWidget(row, self.COL_ACTIONS, actions_widget)

    def get_selected_path(self) -> Optional[str]:
        row = self.currentRow()
        if 0 <= row < len(self.results):
            return self.results[row].absolute_path
        return None

    def _on_double_click(self, index) -> None:
        row = index.row()
        if 0 <= row < len(self.results):
            self.reveal_requested.emit(self.results[row].absolute_path)

    def _show_context_menu(self, pos) -> None:
        row = self.rowAt(pos.y())
        if row < 0 or row >= len(self.results):
            return

        res = self.results[row]
        menu = QMenu(self)

        copy_act = menu.addAction("Copy Absolute Path (Ctrl+C)")
        reveal_act = menu.addAction("Reveal in Windows Explorer (Enter)")
        open_act = menu.addAction("Open Document")

        copy_act.triggered.connect(lambda: self.copy_path_requested.emit(res.absolute_path))
        reveal_act.triggered.connect(lambda: self.reveal_requested.emit(res.absolute_path))
        open_act.triggered.connect(lambda: self.open_file_requested.emit(res.absolute_path))

        menu.exec(self.viewport().mapToGlobal(pos))

    def keyPressEvent(self, event) -> None:
        if event.matches(QKeySequence.Copy):
            selected_path = self.get_selected_path()
            if selected_path:
                self.copy_path_requested.emit(selected_path)
                event.accept()
                return
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            selected_path = self.get_selected_path()
            if selected_path:
                self.reveal_requested.emit(selected_path)
                event.accept()
                return
        super().keyPressEvent(event)
