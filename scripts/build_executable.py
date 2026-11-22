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
        "--hidden-import=PySide6.QtCore",
        "--hidden-import=PySide6.QtGui",
        "--hidden-import=PySide6.QtWidgets",
        "--hidden-import=watchdog",
        "--hidden-import=watchdog.observers",
        "--hidden-import=watchdog.observers.winapi",
        "--hidden-import=sqlite3",
        "--hidden-import=openpyxl",
        "--collect-submodules=watchdog",
        "--collect-submodules=openpyxl",
        "--exclude-module=PySide6.QtWebEngineCore",
        "--exclude-module=PySide6.QtWebEngineWidgets",
        "--exclude-module=PySide6.QtWebEngineQuick",
        "--exclude-module=PySide6.Qt3DCore",
        "--exclude-module=PySide6.Qt3DRender",
        "--exclude-module=PySide6.QtQuick",
        "--exclude-module=PySide6.QtQml",
        "--exclude-module=PySide6.QtDesigner",
        "--exclude-module=PySide6.QtBluetooth",
        "--exclude-module=PySide6.QtSensors",
        "--exclude-module=PySide6.QtSerialPort",
        "--exclude-module=PySide6.QtVirtualKeyboard",
        "--exclude-module=PySide6.QtPositioning",
        "--exclude-module=PySide6.QtSpatialAudio",
        str(project_root / "app" / "main.py"),
    ]

    print(f"Executing command:\n{' '.join(cmd)}\n")
    res = subprocess.run(cmd)

    if res.returncode == 0:
        exe_path = dist_dir / "InvoiceLocator" / "InvoiceLocator.exe"
        dist_folder = dist_dir / "InvoiceLocator"
        total_size = sum(
            os.path.getsize(os.path.join(dp, f))
            for dp, _, fns in os.walk(dist_folder)
            for f in fns
        )
        file_count = sum(len(fns) for _, _, fns in os.walk(dist_folder))
        print("\n" + "=" * 60)
        print("BUILD SUCCESSFUL!")
        print(f"Executable location:       {exe_path}")
        print(f"Total Distribution Files:  {file_count:,}")
        print(f"Total Distribution Size:   {total_size / (1024 * 1024):.2f} MB")
        print("=" * 60)
    else:
        print(f"\nBUILD FAILED with exit code {res.returncode}")

    return res.returncode


if __name__ == "__main__":
    sys.exit(build_executable())
