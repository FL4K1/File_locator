# Deployment & Packaging Guide: Invoice Locator

## 1. System Requirements & Prerequisites
- **Target OS**: Windows 10 (Build 19041+) or Windows 11 (64-bit)
- **Minimum Hardware**: 2 CPU cores, 4 GB RAM, 250 MB free disk space for application & index database.
- **Runtime Dependencies**: Zero external dependencies required for end-users when using the compiled standalone executable.
- **Build Environment**: Python 3.10+ (64-bit) with `pip install PySide6 watchdog psutil pyinstaller`.

---

## 2. Compiling the Standalone Native Windows Executable
To package Invoice Locator into a self-contained desktop application bundle:

```powershell
python scripts/build_executable.py
```

### PyInstaller Configuration Details:
- Entry point: `app/main.py`
- Packaging mode: Onedir / Windowed (`--noconsole`) to avoid opening a terminal window for end-users.
- Output location: `dist\InvoiceLocator\InvoiceLocator.exe`.
- Included assets: Embedded styles, icons, and database migration templates.
- Hidden imports bundled: `PySide6.QtCore`, `PySide6.QtGui`, `PySide6.QtWidgets`, `watchdog.observers.read_directory_changes`, `sqlite3`.

---

## 3. Client Filesystem Layout at Runtime
Invoice Locator operates entirely within the user's personal profile directory without requiring administrator privileges:

```
%LOCALAPPDATA%\InvoiceLocator\
├── config\
│   └── settings.json          # Persistent user preferences & root configurations
├── data\
│   ├── invoices.db            # SQLite WAL database (indexed filenames & paths)
│   ├── invoices.db-wal        # Write-Ahead Log
│   └── invoices.db-shm        # Shared-memory index
└── logs\
    ├── app.log                # Rotating operational log file (max 5 MB)
    └── app.log.1
```

---

## 4. Enterprise Rollout & Silent Installation
For deployment via Microsoft Intune, SCCM, or Group Policy:
1. Compress `dist\InvoiceLocator\` into `InvoiceLocator_v1.0.0.zip`.
2. Extract to `%LOCALAPPDATA%\Programs\InvoiceLocator\`.
3. Create a shortcut in `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Invoice Locator.lnk` pointing to `%LOCALAPPDATA%\Programs\InvoiceLocator\InvoiceLocator.exe`.
4. Upgrades and re-deployments preserve `%LOCALAPPDATA%\InvoiceLocator\data\invoices.db`, requiring zero re-indexing after application updates.
