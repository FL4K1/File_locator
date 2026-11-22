# Invoice Locator — Complete Terminal Testing Guide

This document contains all terminal commands, scripts, and workflows to test **Invoice Locator** and verify all of its features on Windows 10/11.

---

## Table of Contents
1. [Prerequisites & Environment Setup](#1-prerequisites--environment-setup)
2. [Interactive Desktop Application (GUI)](#2-interactive-desktop-application-gui)
3. [Automated End-to-End Verification](#3-automated-end-to-end-verification)
4. [Clean-Machine Packaging & CLI Headless Verification](#4-clean-machine-packaging--cli-headless-verification)
5. [Full Regression & Unit Test Suites](#5-full-regression--unit-test-suites)
6. [Interactive Real-World Feature Test Workflow](#6-interactive-real-world-feature-test-workflow)
7. [Database & Performance Benchmarking](#7-database--performance-benchmarking)

---

## 1. Prerequisites & Environment Setup

Open **PowerShell** or **Command Prompt** and navigate to the project directory:

```powershell
cd "C:\Users\Mudit Joshi\Desktop\Projects\file_locator"
```

Verify your Python environment (Python 3.10+):
```powershell
python --version
pip list
```

---

## 2. Interactive Desktop Application (GUI)

### 2.1 Launch the Standalone Executable (No Python Required)
Tests the self-contained PyInstaller distribution bundle:
```powershell
.\dist\InvoiceLocator\InvoiceLocator.exe
```

### 2.2 Launch Directly from Python Source
Tests the latest application source code directly:
```powershell
python -m app.main
```

### 2.3 Test Windows Single-Instance Mutex & Window Activation
Open a second terminal window while the application is already running and execute:
```powershell
.\dist\InvoiceLocator\InvoiceLocator.exe
```
*Expected Behavior:* The second instance detects the active Win32 Named Mutex (`Local\InvoiceLocator_SingleInstance_Mutex`), calls Windows `SetForegroundWindow` to restore and focus the existing window, and cleanly exits with code `0`.

### 2.4 Launch Multiple Instances (Override Mutex)
To explicitly launch a secondary instance for multi-process testing:
```powershell
python -m app.main --allow-multiple-instances
```

---

## 3. Automated End-to-End Verification

Runs the hands-free end-to-end test suite that spins up an isolated sandbox, generates invoice files, runs searches, simulates live modifications, and validates results:

```powershell
python scripts/verify_e2e.py
```

### What this verifies (14 automated checks):
- Multi-tier nested directory creation (`2026/Q1`, `2026/Q2`)
- Multi-extension duplicate handling (same invoice in `.pdf` and `.xlsx`)
- Exact and prefix search matching
- File Explorer integration (path highlight check)
- Clipboard copy functionality
- Real-time Watchdog event detection on rename and delete
- Full verification status transitions (`[VERIFIED]`, `[STALE]`)

---

## 4. Clean-Machine Packaging & CLI Headless Verification

### 4.1 Automated Clean-Machine Packaging Verification
Simulates running on a clean Windows machine by stripping all Python environments from `PATH`:
```powershell
python scripts/verify_clean_packaging.py
```
*Expected Output:* `ALL 9 CLEAN-MACHINE VERIFICATION STEPS PASSED SUCCESSFULLY!`

### 4.2 Headless Indexing & Search via Standalone Executable
Indexes a directory and performs a search directly from the terminal without opening the UI:
```powershell
# Create a temporary directory with a test file
New-Item -ItemType Directory -Path ".\test_headless_dir" -Force
Set-Content -Path ".\test_headless_dir\INV-2026-CLEAN-01.pdf" -Value "Sample invoice content"

# Run headless indexing
.\dist\InvoiceLocator\InvoiceLocator.exe --headless-verify-index ".\test_headless_dir"

# Clean up
Remove-Item -Recurse -Force ".\test_headless_dir"
```

---

## 5. Full Regression & Unit Test Suites

Run the full pytest suite (40 tests):
```powershell
python -m pytest -v
```

### 5.1 Test Specific Components

#### A. Windows API & Path Canonicalization Tests
Tests 8.3 short paths, non-existent parent paths, and sibling directory distinction (`C:\Invoices` vs `C:\Invoices_Archive`):
```powershell
python -m pytest tests/windows/test_path_canonicalization.py -v
```

#### B. Windows Buffer Overflow & Error Recovery
Tests `ERROR_NOTIFY_ENUM_DIR` (WinError 1022) buffer overflow handling and automatic reconciliation:
```powershell
python -m pytest tests/windows/test_buffer_overflow.py -v
```

#### C. Multi-Process Database Safety & SQLite WAL Concurrency
Tests simultaneous writes, reads, and `PRAGMA integrity_check` across multiple processes:
```powershell
python -m pytest tests/database/test_multiprocess_safety.py -v
```

#### D. Concurrent Filesystem Changes During Active Reconciliation
Tests live file additions, modifications, moves, and deletions while a scan is in-flight:
```powershell
python -m pytest tests/synchronization/test_concurrent_reconciliation.py -v
```

#### E. File Movement and Identity (Inode/File Index)
Tests file renames, movements across subdirectories, and duplicate filename tracking:
```powershell
python -m pytest tests/filesystem/test_movement_and_identity.py -v
```

#### F. Query Parsing, Unicode NFC Normalization & Ranking
Tests adversarial search queries, special characters, and ranking score logic:
```powershell
python -m pytest tests/unit/ -v
```

---

## 6. Interactive Real-World Feature Test Workflow

You can follow this step-by-step PowerShell script to create sample invoices on your disk, index them, and test live background synchronization:

### Step 1: Create a Sample Invoice Directory Tree
```powershell
$testDir = "C:\Users\Mudit Joshi\Desktop\Projects\file_locator\sample_invoices"
New-Item -ItemType Directory -Path "$testDir\2026\Q1" -Force
New-Item -ItemType Directory -Path "$testDir\2026\Q2" -Force
New-Item -ItemType Directory -Path "$testDir\Archive" -Force

Set-Content -Path "$testDir\2026\Q1\INV-2026-001.pdf" -Value "Invoice 001 PDF"
Set-Content -Path "$testDir\2026\Q1\INV-2026-002.xlsx" -Value "Invoice 002 Excel"
Set-Content -Path "$testDir\2026\Q2\INV-2026-001.xlsx" -Value "Duplicate 001 in Excel"
Set-Content -Path "$testDir\Archive\ACME-CORP-9950.pdf" -Value "Acme Corp Invoice"
Write-Host "Sample directory created at: $testDir"
```

### Step 2: Launch the App & Add the Directory
```powershell
.\dist\InvoiceLocator\InvoiceLocator.exe
```
1. Click **"Add Root Directory"** and browse to `sample_invoices`.
2. Notice the background scanner index 4 files.
3. In the search box, search:
   - `INV-2026-001` -> Observe both `.pdf` and `.xlsx` appear (multi-match duplicate handling).
   - `002` -> Matches `INV-2026-002.xlsx` instantly.
   - `ACME` -> Matches `ACME-CORP-9950.pdf`.

### Step 3: Test Live Filesystem Synchronization
While the application remains open, run these commands in PowerShell:

```powershell
# 1. Add a new file
Set-Content -Path "$testDir\2026\Q2\INV-2026-003.pdf" -Value "New Invoice 003"

# 2. Rename a file
Rename-Item -Path "$testDir\Archive\ACME-CORP-9950.pdf" -NewName "ACME-CORP-9999.pdf"

# 3. Move a file to another folder
Move-Item -Path "$testDir\2026\Q1\INV-2026-002.xlsx" -Destination "$testDir\Archive\"
```
*Expected Behavior:* Search in the app immediately without clicking re-scan:
- Searching `003` finds the newly added invoice.
- Searching `9999` finds the renamed invoice.
- Clicking **"Open Folder"** on `INV-2026-002.xlsx` opens the new `Archive` location.

### Step 4: Cleanup Sample Invoices
```powershell
Remove-Item -Recurse -Force "$testDir"
```

---

## 7. Database & Performance Benchmarking

### 7.1 Verify SQLite Database Integrity via CLI
Inspect the local SQLite index directly:
```powershell
python -c "import sqlite3; conn = sqlite3.connect('database/invoice_index.db'); print('Integrity:', conn.execute('PRAGMA integrity_check;').fetchall()); print('Total Files:', conn.execute('SELECT count(*) FROM indexed_files;').fetchone()[0]); conn.close()"
```

### 7.2 Run the Performance Benchmark Test
Validates scanning speed and sub-millisecond search latencies:
```powershell
python -m pytest tests/performance/test_benchmarks.py -v -s
```

---

## 8. Testing Batch Invoice Extraction (Excel Manifest)

### 8.1 Run Batch Extraction Automated Unit Tests
```powershell
python -m pytest tests/extraction/ -v
```

### 8.2 Generate a Sample Test Manifest via Python
Create a sample Excel manifest with various test cases:
```powershell
python -c "import openpyxl; wb=openpyxl.Workbook(); ws=wb.active; ws.append(['Invoice Name', 'File Type', 'Match Mode', 'Priority', 'Notes']); ws.append(['ME-Assignment1-RJ', 'pdf', 'exact', 'all', 'Class Assignment']); ws.append(['EE Mid Sem', '', 'prefix', 'all', 'Midterm']); wb.save('sample_manifest.xlsx'); print('Saved sample_manifest.xlsx')"
```

### 8.3 Test in GUI:
1. Launch `.\dist\InvoiceLocator\InvoiceLocator.exe` (or `python -m app.main`).
2. Click **"Batch Extract"** in the sidebar.
3. Select `sample_manifest.xlsx` as the **Input Excel Manifest**.
4. Select or create an output destination folder (e.g. `C:\Users\Mudit Joshi\Desktop\Extracted_Invoices`).
5. Choose conflict handling strategy (Rename / Skip / Overwrite).
6. Click **"🚀 Start Batch Extraction"**.
7. Observe real-time progress bar and metrics.
8. Click **"📄 Open Updated Excel Report"** or **"📁 Open Destination Folder"** to inspect results.

---

## 9. Summary of All Quick Commands

| Test Objective | Terminal Command |
| :--- | :--- |
| **Launch Standalone GUI** | `.\dist\InvoiceLocator\InvoiceLocator.exe` |
| **Launch Python GUI** | `python -m app.main` |
| **Batch Extraction Tests** | `python -m pytest tests/extraction/ -v` |
| **Automated End-to-End Suite** | `python scripts/verify_e2e.py` |
| **Clean Packaging Verification** | `python scripts/verify_clean_packaging.py` |
| **Run All 52 Unit/Regression Tests** | `python -m pytest -v` |
| **Test Multi-Process Safety** | `python -m pytest tests/database/test_multiprocess_safety.py -v` |
| **Test WinAPI Buffer Overflow** | `python -m pytest tests/windows/test_buffer_overflow.py -v` |
| **Test 8.3 Path Canonicalization** | `python -m pytest tests/windows/test_path_canonicalization.py -v` |
| **Inspect DB Integrity** | `python -c "import sqlite3; c=sqlite3.connect('database/invoice_index.db'); print(c.execute('PRAGMA integrity_check').fetchall())"` |
