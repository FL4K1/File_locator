import os
from pathlib import Path

from app.application.file_access_service import FileAccessService


def test_file_exists_check(temp_dir: Path):
    f = temp_dir / "sample_invoice.pdf"
    f.write_text("test")

    assert FileAccessService.file_exists(str(f)) is True
    assert FileAccessService.file_exists(str(temp_dir / "non_existent.pdf")) is False


def test_copy_text_normalization(temp_dir: Path):
    path_str = str(temp_dir / "folder" / "INV-001.pdf")
    copy_text = FileAccessService.get_copy_text(path_str)

    assert copy_text == os.path.normpath(path_str)
    assert not copy_text.endswith("/")
