import argparse
import os
import platform
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List

# Ensure project root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    import psutil
except ImportError:
    psutil = None

from app.application.indexing_service import IndexingService
from app.application.root_management_service import RootManagementService
from app.application.search_service import SearchService
from app.config.settings import AppSettings
from app.domain.enums import SearchMode
from app.domain.models import RootDirectory
from app.infrastructure.database.connection import DatabaseConnectionManager, DatabaseWriter
from app.infrastructure.database.repositories import (
    SqliteFileRepository,
    SqliteRootRepository,
    SqliteScanRunRepository,
)
from scripts.benchmark_dataset_generator import generate_synthetic_invoices


def get_system_specs() -> dict:
    specs = {
        "os": f"{platform.system()} {platform.release()} (Build {platform.version()})",
        "processor": platform.processor() or "x86_64",
        "python": sys.version.split()[0],
    }
    if psutil:
        mem = psutil.virtual_memory()
        specs["total_ram_gb"] = round(mem.total / (1024**3), 2)
        specs["cpu_count_logical"] = psutil.cpu_count(logical=True)
        specs["cpu_count_physical"] = psutil.cpu_count(logical=False)
    return specs


def run_benchmark(dataset_size: int = 100_000, batch_size: int = 1000) -> dict:
    print("\n" + "=" * 60)
    print(f"BENCHMARK RUN: {dataset_size:,} INVOICE FILES (Batch Size: {batch_size})")
    print("=" * 60)

    specs = get_system_specs()
    print(f"OS: {specs['os']}")
    print(f"Python: {specs['python']}")
    if "total_ram_gb" in specs:
        print(f"RAM: {specs['total_ram_gb']} GB, Cores: {specs.get('cpu_count_logical')}")

    # Prepare directories
    temp_root = Path("benchmark_data") / f"dataset_{dataset_size}"
    temp_app_data = Path("benchmark_data") / f"app_data_{dataset_size}"

    if temp_app_data.exists():
        shutil.rmtree(temp_app_data, ignore_errors=True)

    # 1. Dataset generation
    if not temp_root.exists() or len(list(temp_root.rglob("*.*"))) < dataset_size:
        print(f"\n[1/5] Generating {dataset_size:,} synthetic files at {temp_root}...")
        gen_start = time.perf_counter()
        generate_synthetic_invoices(temp_root, total_files=dataset_size)
        gen_duration = time.perf_counter() - gen_start
        print(f"Generated dataset in {gen_duration:.2f} seconds.")
    else:
        print(f"\n[1/5] Using existing synthetic dataset at {temp_root}...")

    # 2. Database setup
    print("\n[2/5] Initializing local SQLite database...")
    settings = AppSettings(
        data_dir_override=str(temp_app_data),
        batch_size=batch_size,
    )
    conn_mgr = DatabaseConnectionManager(settings.database_path)
    db_writer = DatabaseWriter(conn_mgr)
    db_writer.start()

    root_repo = SqliteRootRepository(conn_mgr, db_writer)
    scan_repo = SqliteScanRunRepository(conn_mgr, db_writer)
    file_repo = SqliteFileRepository(conn_mgr, db_writer)

    root_service = RootManagementService(root_repo)
    indexing_service = IndexingService(root_repo, file_repo, scan_repo, settings)
    search_service = SearchService(file_repo)

    root = root_service.add_root(str(temp_root), display_name=f"Benchmark_{dataset_size}")

    # 3. Benchmark Indexing
    print(f"\n[3/5] Starting full recursive scan and batched indexing ({dataset_size:,} files)...")
    process = psutil.Process() if psutil else None
    mem_before = process.memory_info().rss / (1024 * 1024) if process else 0

    idx_start = time.perf_counter()
    scan_run = indexing_service.scan_root(root.id)
    idx_duration = time.perf_counter() - idx_start

    mem_after = process.memory_info().rss / (1024 * 1024) if process else 0
    throughput = scan_run.files_inserted / idx_duration if idx_duration > 0 else 0

    db_file_size = settings.database_path.stat().st_size / (1024 * 1024)
    wal_path = settings.database_path.with_name(f"{settings.database_path.name}-wal")
    wal_file_size = wal_path.stat().st_size / (1024 * 1024) if wal_path.exists() else 0

    print(f"Indexing Complete!")
    print(f"  Files Indexed:      {scan_run.files_inserted:,}")
    print(f"  Duration:           {idx_duration:.2f} s")
    print(f"  Throughput:         {throughput:.1f} files/sec")
    print(f"  Database Size:      {db_file_size:.2f} MB")
    print(f"  WAL File Size:      {wal_file_size:.2f} MB")
    print(f"  Memory (RSS):       {mem_before:.1f} MB -> {mem_after:.1f} MB (Delta: +{mem_after - mem_before:.1f} MB)")

    # 4. Benchmark Search Latency
    print("\n[4/5] Benchmarking Search Latency (Exact, Prefix, Substring, Duplicates)...")

    # Sample query terms dynamically scaled to dataset
    start_idx = max(int(dataset_size * 0.2), 100)
    end_idx = min(start_idx + 100, dataset_size)
    exact_terms = [f"INV-2026-{i:07d}" for i in range(start_idx, end_idx)]
    prefix_terms = ["INV-2026", "INV-DUP", "BILL-2026", "PAYMENT_VOUCHER"]
    max_dup = int(dataset_size * 0.05)
    duplicate_terms = [f"INV-DUP-2026-{i:05d}" for i in range(min(10, max_dup), min(30, max_dup))]

    def measure_latencies(terms: List[str], mode=SearchMode.ALL) -> List[float]:
        lats = []
        for t in terms:
            t0 = time.perf_counter()
            res = search_service.search(t, mode=mode, limit=100)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            lats.append(elapsed_ms)
        return lats

    exact_lats = measure_latencies(exact_terms, mode=SearchMode.EXACT)
    exact_lats.sort()
    exact_p50 = exact_lats[len(exact_lats) // 2]
    exact_p95 = exact_lats[int(len(exact_lats) * 0.95)]
    exact_p99 = exact_lats[int(len(exact_lats) * 0.99)]

    print(f"  Exact Search (100 queries):")
    print(f"    P50: {exact_p50:.2f} ms | P95: {exact_p95:.2f} ms | P99: {exact_p99:.2f} ms | Min: {min(exact_lats):.2f} ms | Max: {max(exact_lats):.2f} ms")

    prefix_lats = measure_latencies(prefix_terms * 10, mode=SearchMode.PREFIX)
    prefix_lats.sort()
    prefix_p50 = prefix_lats[len(prefix_lats) // 2]
    prefix_p95 = prefix_lats[int(len(prefix_lats) * 0.95)]

    print(f"  Prefix Search (40 queries):")
    print(f"    P50: {prefix_p50:.2f} ms | P95: {prefix_p95:.2f} ms")

    # Test duplicate retrieval
    dup_results = search_service.search("INV-DUP-2026-00010")
    print(f"  Duplicate Invoice Query ('INV-DUP-2026-00010'): Found {len(dup_results)} matching entries in different folders.")

    db_writer.stop()

    # 5. Measure Startup Restoration & Reconciliation Time
    print("\n[5/5] Benchmarking Cold Startup Restoration & Reconciliation Time...")
    t_restart_start = time.perf_counter()
    new_conn_mgr = DatabaseConnectionManager(settings.database_path)
    new_writer = DatabaseWriter(new_conn_mgr)
    new_writer.start()
    new_root_repo = SqliteRootRepository(new_conn_mgr, new_writer)
    new_scan_repo = SqliteScanRunRepository(new_conn_mgr, new_writer)
    new_file_repo = SqliteFileRepository(new_conn_mgr, new_writer)
    new_search_service = SearchService(new_file_repo)
    new_indexing_service = IndexingService(new_root_repo, new_file_repo, new_scan_repo, settings)

    t_restore_elapsed_ms = (time.perf_counter() - t_restart_start) * 1000.0
    print(f"  Cold Database Restoration Time: {t_restore_elapsed_ms:.2f} ms")

    # Immediate search on cold start
    t0 = time.perf_counter()
    cold_results = new_search_service.search(exact_terms[0], mode=SearchMode.EXACT)
    cold_search_ms = (time.perf_counter() - t0) * 1000.0
    print(f"  First Search on Cold Start: {cold_search_ms:.2f} ms (Found {len(cold_results)} records)")

    # Startup reconciliation time
    t_reconcile_start = time.perf_counter()
    reconciled_scan = new_indexing_service.scan_root(root.id)
    t_reconcile_sec = time.perf_counter() - t_reconcile_start
    print(f"  Startup Reconciliation Scan: {t_reconcile_sec:.2f} s ({reconciled_scan.files_discovered:,} verified)")

    new_writer.stop()

    report = {
        "dataset_size": dataset_size,
        "batch_size": batch_size,
        "files_indexed": scan_run.files_inserted,
        "index_duration_sec": round(idx_duration, 2),
        "throughput_files_per_sec": round(throughput, 1),
        "db_size_mb": round(db_file_size, 2),
        "wal_size_mb": round(wal_file_size, 2),
        "exact_p50_ms": round(exact_p50, 2),
        "exact_p95_ms": round(exact_p95, 2),
        "exact_p99_ms": round(exact_p99, 2),
        "prefix_p50_ms": round(prefix_p50, 2),
        "prefix_p95_ms": round(prefix_p95, 2),
        "duplicate_count": len(dup_results),
        "specs": specs,
    }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=100_000)
    parser.add_argument("--batch", type=int, default=1000)
    args = parser.parse_args()

    report = run_benchmark(dataset_size=args.count, batch_size=args.batch)
    print("\nBenchmark completed successfully.")
