import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.application.file_access_service import FileAccessService
from app.config.settings import AppSettings
from app.infrastructure.logging.logger import get_logger

logger = get_logger("settings_view")


class SettingsView(QWidget):
    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        # Header Title
        title_box = QVBoxLayout()
        title_label = QLabel("System Settings")
        title_label.setObjectName("viewTitle")
        subtitle_label = QLabel("Configure indexing performance, exclusion rules, and storage")
        subtitle_label.setObjectName("viewSubtitle")
        title_box.addWidget(title_label)
        title_box.addWidget(subtitle_label)
        layout.addLayout(title_box)

        # Settings Card
        card = QFrame()
        card.setObjectName("cardFrame")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 20, 20, 20)
        card_layout.setSpacing(16)

        # Batch Size
        batch_layout = QHBoxLayout()
        batch_lbl = QLabel("Indexing Batch Size:")
        batch_lbl.setStyleSheet("font-weight: 500;")
        self.batch_combo = QComboBox()
        for sz in [500, 1000, 2000, 5000]:
            self.batch_combo.addItem(f"{sz} records per transaction", sz)
        idx = self.batch_combo.findData(self.settings.batch_size)
        if idx >= 0:
            self.batch_combo.setCurrentIndex(idx)
        batch_layout.addWidget(batch_lbl)
        batch_layout.addStretch()
        batch_layout.addWidget(self.batch_combo)
        card_layout.addLayout(batch_layout)

        # Debounce Delay
        debounce_layout = QHBoxLayout()
        debounce_lbl = QLabel("Search Debounce Delay (ms):")
        debounce_lbl.setStyleSheet("font-weight: 500;")
        self.debounce_spin = QSpinBox()
        self.debounce_spin.setRange(50, 1000)
        self.debounce_spin.setSingleStep(25)
        self.debounce_spin.setValue(self.settings.debounce_delay_ms)
        debounce_layout.addWidget(debounce_lbl)
        debounce_layout.addStretch()
        debounce_layout.addWidget(self.debounce_spin)
        card_layout.addLayout(debounce_layout)

        # Include Hidden Files
        self.chk_hidden = QCheckBox("Include Hidden Files and Folders")
        self.chk_hidden.setChecked(self.settings.include_hidden)
        card_layout.addWidget(self.chk_hidden)

        # Follow Symlinks
        self.chk_symlinks = QCheckBox("Follow Symbolic Links / Reparse Points (Not recommended)")
        self.chk_symlinks.setChecked(self.settings.follow_symlinks)
        card_layout.addWidget(self.chk_symlinks)

        # Excluded directory names
        card_layout.addWidget(QLabel("Excluded Directory Names (comma-separated):"))
        self.txt_exclusions = QLineEdit()
        self.txt_exclusions.setText(", ".join(sorted(self.settings.excluded_directory_names)))
        card_layout.addWidget(self.txt_exclusions)

        # Storage paths
        card_layout.addWidget(QLabel("Database Storage Location:"))
        db_path_layout = QHBoxLayout()
        self.txt_db_path = QLineEdit(str(self.settings.database_path))
        self.txt_db_path.setReadOnly(True)
        btn_open_db = QPushButton("Open Folder")
        btn_open_db.setProperty("actionBtn", "true")
        btn_open_db.clicked.connect(lambda: self._open_folder(self.settings.database_dir))
        db_path_layout.addWidget(self.txt_db_path)
        db_path_layout.addWidget(btn_open_db)
        card_layout.addLayout(db_path_layout)

        card_layout.addWidget(QLabel("Application Logs Location:"))
        log_path_layout = QHBoxLayout()
        self.txt_log_path = QLineEdit(str(self.settings.logs_dir))
        self.txt_log_path.setReadOnly(True)
        btn_open_logs = QPushButton("Open Folder")
        btn_open_logs.setProperty("actionBtn", "true")
        btn_open_logs.clicked.connect(lambda: self._open_folder(self.settings.logs_dir))
        log_path_layout.addWidget(self.txt_log_path)
        log_path_layout.addWidget(btn_open_logs)
        card_layout.addLayout(log_path_layout)

        # Save Button
        btn_save = QPushButton("Save Settings")
        btn_save.setObjectName("primaryBtn")
        btn_save.setCursor(Qt.PointingHandCursor)
        btn_save.clicked.connect(self._save_settings)
        card_layout.addWidget(btn_save)

        layout.addWidget(card)
        layout.addStretch()

    def _open_folder(self, folder_path: Path) -> None:
        FileAccessService.reveal_in_explorer(str(folder_path))

    def _save_settings(self) -> None:
        self.settings.batch_size = self.batch_combo.currentData()
        self.settings.debounce_delay_ms = self.debounce_spin.value()
        self.settings.include_hidden = self.chk_hidden.isChecked()
        self.settings.follow_symlinks = self.chk_symlinks.isChecked()

        # Parse exclusions
        raw_excl = self.txt_exclusions.text()
        excl_set = {x.strip().lower() for x in raw_excl.split(",") if x.strip()}
        self.settings.excluded_directory_names = excl_set

        self.settings.save_to_file()
        QMessageBox.information(self, "Settings Saved", "Application settings have been saved successfully.")
