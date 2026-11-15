import os
import shutil
import tempfile
from pathlib import Path
from typing import Generator

import pytest

from app.config.settings import AppSettings
from app.infrastructure.database.connection import DatabaseConnectionManager, DatabaseWriter
from app.infrastructure.database.repositories import (
    SqliteFileRepository,
    SqliteRootRepository,
    SqliteScanRunRepository,
)


@pytest.fixture
def temp_dir() -> Generator[Path, None, None]:
    d = tempfile.mkdtemp(prefix="invoice_locator_test_")
    path = Path(d)
    yield path
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def temp_settings(temp_dir: Path) -> AppSettings:
    return AppSettings(data_dir_override=str(temp_dir / "app_data"))


@pytest.fixture
def db_manager(temp_settings: AppSettings) -> Generator[DatabaseConnectionManager, None, None]:
    mgr = DatabaseConnectionManager(temp_settings.database_path)
    yield mgr


@pytest.fixture
def db_writer(db_manager: DatabaseConnectionManager) -> Generator[DatabaseWriter, None, None]:
    writer = DatabaseWriter(db_manager)
    writer.start()
    yield writer
    writer.stop()


@pytest.fixture
def root_repo(db_manager: DatabaseConnectionManager, db_writer: DatabaseWriter) -> SqliteRootRepository:
    return SqliteRootRepository(db_manager, db_writer)


@pytest.fixture
def scan_repo(db_manager: DatabaseConnectionManager, db_writer: DatabaseWriter) -> SqliteScanRunRepository:
    return SqliteScanRunRepository(db_manager, db_writer)


@pytest.fixture
def file_repo(db_manager: DatabaseConnectionManager, db_writer: DatabaseWriter) -> SqliteFileRepository:
    return SqliteFileRepository(db_manager, db_writer)
