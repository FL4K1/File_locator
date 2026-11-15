import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional, Set


@dataclass
class AppSettings:
    app_name: str = "Invoice Locator"
    version: str = "1.0.0"
    data_dir_override: Optional[str] = None
    batch_size: int = 1000
    scan_queue_size: int = 10000
    include_hidden: bool = False
    follow_symlinks: bool = False
    debounce_delay_ms: int = 200
    max_search_results: int = 250
    search_page_size: int = 50
    log_level: str = "INFO"
    sync_interval_seconds: int = 60
    supported_extensions: Set[str] = field(
        default_factory=lambda: {".pdf", ".xls", ".xlsx", ".xlsm"}
    )
    excluded_directory_names: Set[str] = field(
        default_factory=lambda: {
            "$recycle.bin",
            "system volume information",
            ".git",
            ".svn",
            "node_modules",
            "__pycache__",
            ".pytest_cache",
        }
    )

    @property
    def base_data_dir(self) -> Path:
        if self.data_dir_override:
            path = Path(self.data_dir_override)
        elif sys.platform == "win32" and "LOCALAPPDATA" in os.environ:
            path = Path(os.environ["LOCALAPPDATA"]) / "InvoiceLocator"
        else:
            path = Path.home() / ".invoicelocator"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def database_dir(self) -> Path:
        d = self.base_data_dir / "database"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def database_path(self) -> Path:
        return self.database_dir / "invoice_index.db"

    @property
    def logs_dir(self) -> Path:
        d = self.base_data_dir / "logs"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def backups_dir(self) -> Path:
        d = self.base_data_dir / "backups"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def config_dir(self) -> Path:
        d = self.base_data_dir / "config"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def config_file_path(self) -> Path:
        return self.config_dir / "settings.json"

    def save_to_file(self) -> None:
        data = asdict(self)
        # Convert sets to sorted lists for json serialization
        data["supported_extensions"] = sorted(list(self.supported_extensions))
        data["excluded_directory_names"] = sorted(list(self.excluded_directory_names))
        with open(self.config_file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    @classmethod
    def load_from_file(cls, data_dir_override: Optional[str] = None) -> "AppSettings":
        settings = cls(data_dir_override=data_dir_override)
        path = settings.config_file_path
        if path.exists():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if "supported_extensions" in data:
                    data["supported_extensions"] = set(data["supported_extensions"])
                if "excluded_directory_names" in data:
                    data["excluded_directory_names"] = set(data["excluded_directory_names"])
                if data_dir_override:
                    data["data_dir_override"] = data_dir_override
                return cls(**data)
            except Exception:
                # If reading settings fails, use defaults
                pass
        return settings
