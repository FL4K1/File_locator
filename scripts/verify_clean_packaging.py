import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run_clean_machine_validation() -> bool:
    print("=" * 70)
    print("CLEAN-MACHINE PACKAGING & DEPLOYMENT VALIDATION SUITE")
    print("=" * 70)

    project_root = Path(__file__).resolve().parent.parent
    dist_source = project_root / "dist" / "InvoiceLocator"
    exe_source = dist_source / "InvoiceLocator.exe"

    if not exe_source.exists():
        print(f"Error: Executable not found at {exe_source}. Please build it first.")
        return False

    # 1. Distribution Size Calculation
    total_size = sum(
        os.path.getsize(os.path.join(dp, f))
        for dp, _, fns in os.walk(dist_source)
        for f in fns
    )
    file_count = sum(len(fns) for _, _, fns in os.walk(dist_source))
    print(f"\n[Step 1] Measuring PyInstaller Distribution Payload:")
    print(f"  Distribution Location:     {dist_source}")
    print(f"  Total Distribution Files:  {file_count:,}")
    print(f"  Total Distribution Size:   {total_size / (1024 * 1024):.2f} MB")
    print(f"  Main Executable Stub Size: {exe_source.stat().st_size / (1024 * 1024):.2f} MB")

    # 2. Setup Clean Simulated Machine Environment
    print("\n[Step 2] Setting up clean-machine isolated directory structure...")
    clean_env_root = Path(tempfile.mkdtemp(prefix="clean_machine_env_"))
    clean_app_dir = clean_env_root / "ProgramFiles" / "InvoiceLocator"
    clean_localappdata = clean_env_root / "UserAppData" / "Local"
    clean_invoice_dir = clean_env_root / "AccountingDocuments"

    clean_invoice_dir.mkdir(parents=True)
    clean_localappdata.mkdir(parents=True)

    # Copy entire distribution
    print(f"  Deploying distribution bundle to {clean_app_dir}...")
    shutil.copytree(dist_source, clean_app_dir)

    deployed_exe = clean_app_dir / "InvoiceLocator.exe"
    assert deployed_exe.exists(), "Deployed executable not found!"

    # 3. Create initial test invoices
    print("\n[Step 3] Staging initial invoice documents on clean filesystem...")
    (clean_invoice_dir / "INV-2026-CLEAN-01.pdf").write_text("Clean test invoice 1")
    (clean_invoice_dir / "INV-2026-CLEAN-02.xlsx").write_text("Clean test invoice 2")

    # 4. Construct Sanitized Environment without Python on PATH
    print("\n[Step 4] Sanitizing process environment (removing Python from PATH)...")
    clean_env = os.environ.copy()
    clean_env["LOCALAPPDATA"] = str(clean_localappdata)
    clean_env.pop("PYTHONPATH", None)
    clean_env.pop("PYTHONHOME", None)

    # Filter out Python directories from PATH
    orig_path = clean_env.get("PATH", "").split(os.pathsep)
    filtered_path = [
        p for p in orig_path
        if "python" not in p.lower() and "anaconda" not in p.lower() and "miniconda" not in p.lower()
    ]
    clean_env["PATH"] = os.pathsep.join(filtered_path)

    # 5. Launch Clean Executable: Initial Index & Search
    print("\n[Step 5] Launching standalone executable in sanitized clean environment...")
    cmd_init = [
        str(deployed_exe),
        "--allow-multiple-instances",
        "--headless-verify-index",
        str(clean_invoice_dir),
    ]
    res1 = subprocess.run(cmd_init, env=clean_env, capture_output=True, text=True, timeout=30.0)

    print(f"  Process Return Code: {res1.returncode}")
    print(f"  Process Output:\n{res1.stdout}")
    if res1.stderr:
        print(f"  Process Stderr:\n{res1.stderr}")

    assert res1.returncode == 0, f"Clean execution failed with code {res1.returncode}"
    assert "VERIFY_FROZEN: True" in res1.stdout, "Executable did not report running as frozen binary!"
    assert "VERIFY_INDEXED_COUNT: 2" in res1.stdout, "Expected 2 indexed files!"
    assert "VERIFY_SEARCH_FOUND: 1" in res1.stdout, "Search for INV-2026-CLEAN-01 failed!"

    # Verify database file created in clean LOCALAPPDATA
    db_file = clean_localappdata / "InvoiceLocator" / "database" / "invoice_index.db"
    assert db_file.exists(), f"Database file was not created in {db_file}"
    print(f"  Verified persisted database created at: {db_file} ({db_file.stat().st_size} bytes)")

    # 6. Add new invoice while offline
    print("\n[Step 6] Adding new invoice while application is closed...")
    (clean_invoice_dir / "INV-2026-CLEAN-03.pdf").write_text("Clean test invoice 3")

    # 7. Simulate Application Upgrade (overwrite binaries in ProgramFiles while keeping LocalAppData)
    print("\n[Step 7] Simulating in-place application upgrade (re-deploying binaries)...")
    shutil.rmtree(clean_app_dir)
    shutil.copytree(dist_source, clean_app_dir)
    assert deployed_exe.exists()

    # 8. Re-launch Upgraded Executable: Verify Data Persistence & Upgrade Safety
    print("\n[Step 8] Re-launching upgraded application to verify persistence & upgrade safety...")
    res2 = subprocess.run(cmd_init, env=clean_env, capture_output=True, text=True, timeout=30.0)

    print(f"  Process Return Code: {res2.returncode}")
    print(f"  Process Output:\n{res2.stdout}")
    assert res2.returncode == 0, f"Post-upgrade execution failed with code {res2.returncode}"
    assert "VERIFY_INDEXED_COUNT: 3" in res2.stdout, "Expected 3 indexed files after upgrade reconciliation!"
    assert "VERIFY_SEARCH_FOUND: 1" in res2.stdout, "Search verification failed after upgrade!"

    print("\n[Step 9] Cleaning up simulation environment...")
    shutil.rmtree(clean_env_root, ignore_errors=True)

    print("\n" + "=" * 70)
    print("ALL CLEAN-MACHINE PACKAGING & UPGRADE VALIDATIONS PASSED!")
    print("=" * 70)
    return True


if __name__ == "__main__":
    success = run_clean_machine_validation()
    sys.exit(0 if success else 1)
