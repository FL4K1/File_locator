import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.config.settings import AppSettings
from app.infrastructure.database.connection import DatabaseConnectionManager, DatabaseWriter
from app.infrastructure.database.repositories import (
    SqliteFileRepository,
    SqliteRootRepository,
    SqliteScanRunRepository,
)


def benchmark_batches():
    source_root = Path("benchmark_data/dataset_100000")
    if not source_root.exists():
        print("Source root does not exist.")
        return

    batch_sizes = [500, 1000, 2000, 5000]
    results = {}

    print("Benchmarking Batch Sizes on 100K Dataset:")
    print("-" * 50)

    for bsz in batch_sizes:
        db_dir = Path(f"benchmark_data/batch_test_{bsz}")
        shutil.rmtree(db_dir, ignore_errors=True)

        settings = AppSettings(data_dir_override=str(db_dir), batch_size=bsz)
        conn_mgr = DatabaseConnectionManager(settings.database_path)
        db_writer = DatabaseWriter(conn_mgr)
        db_writer.start()

        root_repo = SqliteRootRepository(conn_mgr, db_writer)
        scan_repo = SqliteScanRunRepository(conn_mgr, db_writer)
        file_repo = SqliteFileRepository(conn_mgr, db_writer)

        root_service = RootManagementService(root_repo)
        indexing_service = IndexingService(root_repo, file_repo, scan_repo, settings)

        root = root_service.add_root(str(source_root))

        start = time.perf_counter()
        scan_run = indexing_service.scan_root(root.id, batch_size=bsz)
        duration = time.perf_counter() - start

        db_writer.stop()
        shutil.rmtree(db_dir, ignore_errors=True)

        throughput = scan_run.files_inserted / duration if duration > 0 else 0
        results[bsz] = (duration, throughput)
        print(f"Batch Size {bsz:5d} -> Duration: {duration:6.2f}s | Throughput: {throughput:8.1f} files/sec")

    print("-" * 50)
    return results


if __name__ == "__main__":
    benchmark_batches()
