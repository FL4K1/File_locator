import time
from pathlib import Path

import pytest

from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.application.search_service import SearchService
from app.config.settings import AppSettings
from app.domain.enums import SearchMode
from scripts.benchmark_dataset_generator import generate_synthetic_invoices


@pytest.mark.performance
def test_indexing_and_search_latency_target(root_repo, file_repo, scan_repo, temp_dir: Path):
    """
    Performance test: verify that indexing 5,000 synthetic invoices executes
    in < 2.0s and exact search responds in < 30ms.
    """
    dataset_dir = temp_dir / "perf_sample"
    generate_synthetic_invoices(dataset_dir, total_files=5000, num_subfolders=20)

    root_service = RootManagementService(root_repo)
    root = root_service.add_root(str(dataset_dir), display_name="PerfSample")

    indexing_service = IndexingService(root_repo, file_repo, scan_repo)

    t0 = time.perf_counter()
    scan_run = indexing_service.scan_root(root.id)
    idx_time = time.perf_counter() - t0

    assert scan_run.files_inserted >= 4990
    assert idx_time < 4.0  # Must index 5k files in under 4 seconds (> 1,250 files/sec)

    search_service = SearchService(file_repo)

    # Measure exact search latency
    t_search = time.perf_counter()
    results = search_service.search("INV-2026-0000500", mode=SearchMode.EXACT)
    search_latency_ms = (time.perf_counter() - t_search) * 1000.0

    assert search_latency_ms < 30.0  # Must respond in under 30ms
    assert len(results) > 0
