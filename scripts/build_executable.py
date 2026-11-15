import os
import shutil
import subprocess
import sys
from pathlib import Path


def build_executable() -> int:
    project_root = Path(__file__).resolve().parent.parent
    os.chdir(project_root)

    print("=" * 60)
    print("Building Invoice Locator Windows Executable with PyInstaller")
    print("=" * 60)

    dist_dir = project_root / "dist"
    build_dir = project_root / "build"

    # PyInstaller arguments
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--name=InvoiceLocator",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--hidden-import=PySide6",
        "--hidden-import=watchdog",
        "--hidden-import=watchdog.observers",
        "--hidden-import=watchdog.observers.winapi",
        "--hidden-import=sqlite3",
        "--collect-all=PySide6",
        "--collect-all=watchdog",
        str(project_root / "app" / "main.py"),
    ]

    print(f"Executing command:\n{' '.join(cmd)}\n")
    res = subprocess.run(cmd)

    if res.returncode == 0:
        exe_path = dist_dir / "InvoiceLocator" / "InvoiceLocator.exe"
        print("\n" + "=" * 60)
        print("BUILD SUCCESSFUL!")
        print(f"Executable location: {exe_path}")
        print("=" * 60)
    else:
        print(f"\nBUILD FAILED with exit code {res.returncode}")

    return res.returncode


if __name__ == "__main__":
    sys.exit(build_executable())
