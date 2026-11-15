import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from app.config.settings import AppSettings

_configured = False


def setup_logging(settings: Optional[AppSettings] = None) -> None:
    global _configured
    if _configured:
        return

    if settings is None:
        settings = AppSettings.load_from_file()

    log_dir = settings.logs_dir
    log_file = log_dir / "application.log"

    root_logger = logging.getLogger("invoicelocator")
    root_logger.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))

    # Formatter
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] [%(name)s:%(threadName)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Rotating file handler (5 MB, 3 backups)
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    _configured = True


def get_logger(name: str) -> logging.Logger:
    if not _configured:
        setup_logging()
    return logging.getLogger(f"invoicelocator.{name}")
