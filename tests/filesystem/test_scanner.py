import os
import threading
from pathlib import Path

import pytest

from app.config.settings import AppSettings
from app.infrastructure.filesystem.scanner import DirectoryScanner


def test_directory_scanner_nested_hierarchy(temp_dir: Path):
    # Setup test directory tree
    root_path = temp_dir / "InvoiceRoot"
    root_path.mkdir()

    # Subfolders
    sub1 = root_path / "2025" / "Q1" / "Tech"
    sub2 = root_path / "2026" / "Suppliers" / "Europe"
    empty_sub = root_path / "EmptyFolder"

    sub1.mkdir(parents=True)
    sub2.mkdir(parents=True)
    empty_sub.mkdir()

    # Files
    (sub1 / "INV-2025-001.pdf").write_text("dummy")
    (sub1 / "INV-2025-002.XLSX").write_text("dummy")
    (sub1 / "ignored_contract.docx").write_text("dummy")  # Not an invoice

    (sub2 / "INV-2026-999.xlsm").write_text("dummy")
    (sub2 / "INV-2025-001.pdf").write_text("dummy duplicate")  # Same name in different folder
    (sub2 / "notes.txt").write_text("dummy")  # Not an invoice

    scanner = DirectoryScanner()
    all_batches = list(
        scanner.scan_root(
            root_id=1,
            root_path=str(root_path),
            scan_id=1,
            batch_size=2,
        )
    )

    all_files = [f for batch in all_batches for f in batch]

    assert len(all_files) == 4
    filenames = {f.filename for f in all_files}
    assert "INV-2025-001.pdf" in filenames
    assert "INV-2025-002.XLSX" in filenames
    assert "INV-2026-999.xlsm" in filenames

    # Verify duplicate filenames are both discovered and preserved
    duplicates = [f for f in all_files if f.filename == "INV-2025-001.pdf"]
    assert len(duplicates) == 2
    # Verify different relative paths
    assert duplicates[0].relative_path != duplicates[1].relative_path


def test_directory_scanner_unicode_and_special_chars(temp_dir: Path):
    root_path = temp_dir / "UnicodeRoot"
    unicode_dir = root_path / "Factures_Électriques_2026"
    unicode_dir.mkdir(parents=True)

    # Unicode invoice filename
    (unicode_dir / "FACTURE-№-8924_Café.pdf").write_text("dummy")

    scanner = DirectoryScanner()
    batches = list(scanner.scan_root(root_id=1, root_path=str(root_path), scan_id=1))
    files = [f for b in batches for f in b]

    assert len(files) == 1
    assert "FACTURE-№-8924_Café.pdf" in files[0].filename
    assert files[0].extension == ".pdf"


def test_directory_scanner_cancellation(temp_dir: Path):
    root_path = temp_dir / "CancelRoot"
    for i in range(10):
        d = root_path / f"folder_{i}"
        d.mkdir(parents=True)
        (d / f"invoice_{i}.pdf").write_text("dummy")

    cancel_event = threading.Event()
    scanner = DirectoryScanner(cancel_event=cancel_event)

    # Cancel immediately
    cancel_event.set()
    batches = list(scanner.scan_root(root_id=1, root_path=str(root_path), scan_id=1))
    files = [f for b in batches for f in b]

    # Should have aborted cleanly without scanning all folders
    assert len(files) == 0
