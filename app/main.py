import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.application.database_maintenance_service import DatabaseMaintenanceService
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


def main() -> int:
    settings = AppSettings.load_from_file()
    setup_logging(settings)
    logger.info("Initializing Invoice Locator...")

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

    # Start live filesystem synchronization
    sync_service.start()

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
        settings=settings,
    )
    main_win.show()

    logger.info("Invoice Locator UI running.")
    exit_code = app.exec()

    # Clean shutdown
    logger.info("Application exiting - cleaning up background tasks...")
    sync_service.stop()
    db_writer.stop()
    logger.info("Invoice Locator shutdown complete.")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
