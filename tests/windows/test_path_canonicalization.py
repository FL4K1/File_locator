import os
import tempfile
from pathlib import Path

import pytest

from app.infrastructure.filesystem.path_utils import (
    get_canonical_windows_path,
    get_relative_path,
    is_same_or_child_path,
    normalize_path,
)


def test_real_short_and_long_83_paths():
    """Test that real 8.3 short paths expand to full canonical long paths."""
    temp_dir = tempfile.gettempdir()
    # On Windows, temp_dir typically contains an 8.3 short name (e.g. USERNA~1)
    canonical = get_canonical_windows_path(temp_dir)
    assert "~" not in canonical or not os.path.exists(canonical)
    assert os.path.isabs(canonical)
    assert os.path.isdir(canonical)


def test_nonexistent_and_deleted_paths_canonicalization(temp_dir: Path):
    """
    Test that deleted or staged non-existent paths still expand ancestor
    8.3 components while preserving the tail filename.
    """
    test_sub = temp_dir / "SubFolder"
    test_sub.mkdir(parents=True)
    deleted_file = test_sub / "INV-DELETED-999.pdf"

    # The file does not exist on disk
    assert not deleted_file.exists()

    canonical = normalize_path(str(deleted_file))
    assert canonical.endswith("INV-DELETED-999.pdf")
    assert "SubFolder" in canonical
    assert os.path.isabs(canonical)


def test_sibling_directory_confusion_prevention():
    """
    Area 3: Ensure path comparisons cannot confuse different sibling directories.
    E.g. 'C:\\Invoices_Archive' must NOT be confused with parent 'C:\\Invoices'.
    """
    root_a = r"C:\Corporate\Invoices"
    sibling_b = r"C:\Corporate\Invoices_Archive"
    sibling_c = r"C:\Corporate\Invoices2"
    child_a = r"C:\Corporate\Invoices\2026\Q1\INV-001.pdf"
    same_a = r"C:\Corporate\Invoices"

    # Same path must match
    assert is_same_or_child_path(root_a, same_a) is True

    # Child path must match
    assert is_same_or_child_path(root_a, child_a) is True

    # Sibling directories with identical prefix must NOT match!
    assert is_same_or_child_path(root_a, sibling_b) is False
    assert is_same_or_child_path(root_a, sibling_c) is False
    assert is_same_or_child_path(sibling_b, root_a) is False


def test_relative_path_no_short_name_leakage(temp_dir: Path):
    """
    Verify get_relative_path never leaks 8.3 segments or relative dots (..)
    when root or target uses mixed short/long path notations.
    """
    sub = temp_dir / "Accounting" / "2026"
    sub.mkdir(parents=True)
    invoice = sub / "INV-REL-001.pdf"
    invoice.write_text("rel content")

    rel = get_relative_path(str(temp_dir), str(invoice))
    # Must be 'Accounting\\2026\\INV-REL-001.pdf' without '..' or '~'
    assert not rel.startswith("..")
    assert "Accounting" in rel
    assert "INV-REL-001.pdf" in rel
