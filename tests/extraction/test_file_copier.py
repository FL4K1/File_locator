from pathlib import Path
import pytest

from app.domain.enums import ConflictStrategy
from app.infrastructure.filesystem.file_copier import FileCopier


def test_file_copier_standard_copy(tmp_path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    source_dir.mkdir()
    target_dir.mkdir()

    src_file = source_dir / "INV-2026-001.pdf"
    content = b"PDF invoice content binary test"
    src_file.write_bytes(content)

    copier = FileCopier(str(target_dir), conflict_strategy=ConflictStrategy.RENAME)
    res = copier.copy_file(str(src_file))

    assert res.success is True
    assert res.was_conflict is False
    assert res.conflict_action == "none"
    assert Path(res.target_path).exists()
    assert Path(res.target_path).read_bytes() == content
    # Ensure source was NOT touched or deleted
    assert src_file.exists()


def test_file_copier_conflict_rename(tmp_path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    source_dir.mkdir()
    target_dir.mkdir()

    src_file = source_dir / "INV-001.pdf"
    src_file.write_text("source file version 1")

    # Pre-create duplicate in target
    target_existing = target_dir / "INV-001.pdf"
    target_existing.write_text("pre-existing file in target")

    copier = FileCopier(str(target_dir), conflict_strategy=ConflictStrategy.RENAME)
    res = copier.copy_file(str(src_file))

    assert res.success is True
    assert res.was_conflict is True
    assert res.conflict_action == "renamed"
    assert Path(res.target_path).name == "INV-001 (1).pdf"
    assert target_existing.read_text() == "pre-existing file in target"
    assert Path(res.target_path).read_text() == "source file version 1"


def test_file_copier_conflict_skip(tmp_path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    source_dir.mkdir()
    target_dir.mkdir()

    src_file = source_dir / "INV-001.pdf"
    src_file.write_text("source version")

    target_existing = target_dir / "INV-001.pdf"
    target_existing.write_text("original target version")

    copier = FileCopier(str(target_dir), conflict_strategy=ConflictStrategy.SKIP)
    res = copier.copy_file(str(src_file))

    assert res.success is True
    assert res.was_conflict is True
    assert res.conflict_action == "skipped"
    # Target file remained untouched
    assert target_existing.read_text() == "original target version"


def test_file_copier_conflict_overwrite(tmp_path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    source_dir.mkdir()
    target_dir.mkdir()

    src_file = source_dir / "INV-001.pdf"
    src_file.write_text("new incoming version")

    target_existing = target_dir / "INV-001.pdf"
    target_existing.write_text("old target version")

    copier = FileCopier(str(target_dir), conflict_strategy=ConflictStrategy.OVERWRITE)
    res = copier.copy_file(str(src_file))

    assert res.success is True
    assert res.was_conflict is True
    assert res.conflict_action == "overwritten"
    assert target_existing.read_text() == "new incoming version"


def test_file_copier_nonexistent_source(tmp_path):
    target_dir = tmp_path / "target"
    copier = FileCopier(str(target_dir))
    res = copier.copy_file("C:/nonexistent/invoice.pdf")

    assert res.success is False
    assert "does not exist" in res.error
