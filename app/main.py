import ctypes
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.application.database_maintenance_service import DatabaseMaintenanceService
from app.application.extraction_service import ExtractionService
from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.application.search_service import SearchService
from app.application.synchronization_service import SynchronizationService
from app.config.settings import AppSettings
from app.infrastructure.database.connection import DatabaseConnectionManager, DatabaseWriter
from app.infrastructure.database.repositories import (
    SqliteFileRepository,
    SqliteRootRepository,
    SqliteScanRunRepository,
)
from app.infrastructure.logging.logger import get_logger, setup_logging
from app.ui.main_window import MainWindow

logger = get_logger("main")

ERROR_ALREADY_EXISTS = 183
SW_RESTORE = 9


def acquire_single_instance_mutex(mutex_name: str = "Local\\InvoiceLocator_SingleInstance_Mutex"):
    """
    Acquire a Windows named mutex to prevent multiple GUI instances.
    Returns (mutex_handle, is_already_running).
    """
    if sys.platform != "win32":
        return (None, False)

    try:
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        CreateMutexW = kernel32.CreateMutexW
        CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        CreateMutexW.restype = wintypes.HANDLE

        handle = CreateMutexW(None, True, mutex_name)
        last_err = ctypes.get_last_error()
        is_already_running = (last_err == ERROR_ALREADY_EXISTS)
        return (handle, is_already_running)
    except Exception as e:
        logger.warning(f"Could not create single-instance mutex: {e}")
        return (None, False)


def activate_existing_window(window_title: str = "Invoice Locator") -> None:
    """Bring the existing running window to foreground if already active."""
    if sys.platform != "win32":
        return
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        hwnd = user32.FindWindowW(None, window_title)
        if hwnd:
            user32.ShowWindow(hwnd, SW_RESTORE)
            user32.SetForegroundWindow(hwnd)
            logger.info("Activated existing Invoice Locator window.")
    except Exception as e:
        logger.debug(f"Could not activate existing window: {e}")


def main() -> int:
    settings = AppSettings.load_from_file()
    setup_logging(settings)
    logger.info("Initializing Invoice Locator...")

    # Single-Instance Check (unless explicitly overridden via CLI)
    mutex_handle = None
    if "--allow-multiple-instances" not in sys.argv:
        mutex_handle, is_already_running = acquire_single_instance_mutex()
        if is_already_running:
            logger.info("Another instance of Invoice Locator is already active. Gracefully activating existing window.")
            activate_existing_window("Invoice Locator")
            if mutex_handle:
                ctypes.WinDLL("kernel32").CloseHandle(mutex_handle)
            return 0

    # Initialize Persistence Layer
    conn_manager = DatabaseConnectionManager(settings.database_path)
    db_writer = DatabaseWriter(conn_manager)
    db_writer.start()

    # Repositories
    root_repo = SqliteRootRepository(conn_manager, db_writer)
    scan_repo = SqliteScanRunRepository(conn_manager, db_writer)
    file_repo = SqliteFileRepository(conn_manager, db_writer)

    # Application Services
    root_service = RootManagementService(root_repo)
    indexing_service = IndexingService(
        root_repo=root_repo,
        file_repo=file_repo,
        scan_repo=scan_repo,
        settings=settings,
    )
    search_service = SearchService(file_repo)
    sync_service = SynchronizationService(
        root_repo=root_repo,
        file_repo=file_repo,
        indexing_service=indexing_service,
        settings=settings,
    )
    maintenance_service = DatabaseMaintenanceService(
        conn_manager=conn_manager,
        writer=db_writer,
        root_repo=root_repo,
        file_repo=file_repo,
    )
    extraction_service = ExtractionService(
        search_service=search_service,
        settings=settings,
    )

    # Start live filesystem synchronization
    sync_service.start()

    # Headless verification mode for packaging / automated deployment testing
    if "--headless-verify-index" in sys.argv:
        idx = sys.argv.index("--headless-verify-index")
        target_dir = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else None
        if target_dir:
            print(f"VERIFY_FROZEN: {getattr(sys, 'frozen', False)}")
            print(f"VERIFY_DB_PATH: {settings.database_path}")
            existing_roots = root_repo.get_all_roots()
            target_root = None
            resolved_target = str(Path(target_dir).resolve())
            for r in existing_roots:
                if r.absolute_path == target_dir or r.absolute_path == resolved_target:
                    target_root = r
                    break
            if not target_root:
                target_root = root_service.add_root(target_dir, display_name="CleanMachineRoot")

            scan_run = indexing_service.scan_root(target_root.id)
            total = search_service.get_total_indexed()
            print(f"VERIFY_INDEXED_COUNT: {total}")

            res = search_service.search("INV-2026-CLEAN-01")
            print(f"VERIFY_SEARCH_FOUND: {len(res)}")

            sync_service.stop()
            db_writer.stop()
            if mutex_handle:
                try:
                    ctypes.WinDLL("kernel32").CloseHandle(mutex_handle)
                except Exception:
                    pass
            return 0

    # PySide6 Application setup
    app = QApplication(sys.argv)
    app.setApplicationName("Invoice Locator")
    app.setOrganizationName("InvoiceLocator")

    main_win = MainWindow(
        search_service=search_service,
        root_service=root_service,
        indexing_service=indexing_service,
        sync_service=sync_service,
        maintenance_service=maintenance_service,
        extraction_service=extraction_service,
        settings=settings,
    )
    main_win.show()

    logger.info("Invoice Locator UI running.")
    exit_code = app.exec()

    # Clean shutdown
    logger.info("Application exiting - cleaning up background tasks...")
    sync_service.stop()
    db_writer.stop()
    if mutex_handle:
        try:
            ctypes.WinDLL("kernel32").CloseHandle(mutex_handle)
        except Exception:
            pass
    logger.info("Invoice Locator shutdown complete.")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
