import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.domain.enums import ConflictStrategy
from app.infrastructure.logging.logger import get_logger

logger = get_logger("file_copier")


@dataclass(slots=True)
class CopyResult:
    success: bool
    source_path: str
    target_path: str
    file_size: int = 0
    was_conflict: bool = False
    conflict_action: str = "none"  # 'none', 'renamed', 'skipped', 'overwritten'
    error: Optional[str] = None


class FileCopier:
    """
    Safely copies files from indexed locations to the specified target directory.
    Guarantees that source files are NEVER deleted, modified, or moved.
    """

    def __init__(self, target_folder: str, conflict_strategy: ConflictStrategy = ConflictStrategy.RENAME):
        self.target_folder = Path(target_folder).resolve()
        self.conflict_strategy = conflict_strategy
        # Ensure target folder exists
        self.target_folder.mkdir(parents=True, exist_ok=True)

    def copy_file(self, source_path: str, custom_filename: Optional[str] = None) -> CopyResult:
        """
        Copies a single source file to target directory with conflict resolution and integrity verification.
        """
        src = Path(source_path)
        if not src.exists():
            return CopyResult(
                success=False,
                source_path=str(src),
                target_path="",
                error=f"Source file does not exist on disk: {src}",
            )

        if not src.is_file():
            return CopyResult(
                success=False,
                source_path=str(src),
                target_path="",
                error=f"Source path is not a file: {src}",
            )

        filename = custom_filename or src.name
        dest_candidate = self.target_folder / filename

        was_conflict = False
        conflict_action = "none"

        # Check for destination collision
        if dest_candidate.exists():
            was_conflict = True
            if self.conflict_strategy == ConflictStrategy.SKIP:
                logger.info(f"Target '{dest_candidate.name}' already exists. Skipping copy (SKIP strategy).")
                return CopyResult(
                    success=True,
                    source_path=str(src),
                    target_path=str(dest_candidate),
                    file_size=dest_candidate.stat().st_size,
                    was_conflict=True,
                    conflict_action="skipped",
                )
            elif self.conflict_strategy == ConflictStrategy.OVERWRITE:
                conflict_action = "overwritten"
            elif self.conflict_strategy == ConflictStrategy.RENAME:
                dest_candidate = self._find_unique_path(dest_candidate)
                conflict_action = "renamed"

        try:
            # Atomic or safe copy with metadata preservation
            shutil.copy2(str(src), str(dest_candidate))

            # Integrity check: verify target file exists and size matches
            src_size = src.stat().st_size
            dest_size = dest_candidate.stat().st_size
            if src_size != dest_size:
                raise IOError(
                    f"Integrity check failed: source size ({src_size} bytes) != target size ({dest_size} bytes)"
                )

            logger.debug(f"Copied '{src.name}' -> '{dest_candidate}' (conflict={was_conflict}, action={conflict_action})")
            return CopyResult(
                success=True,
                source_path=str(src),
                target_path=str(dest_candidate),
                file_size=dest_size,
                was_conflict=was_conflict,
                conflict_action=conflict_action,
            )
        except Exception as e:
            logger.error(f"Failed to copy '{src}' to '{dest_candidate}': {e}", exc_info=True)
            return CopyResult(
                success=False,
                source_path=str(src),
                target_path=str(dest_candidate),
                was_conflict=was_conflict,
                conflict_action=conflict_action,
                error=str(e),
            )

    @staticmethod
    def _find_unique_path(target_path: Path) -> Path:
        """
        Given C:\\Target\\INV-001.pdf, returns C:\\Target\\INV-001 (1).pdf,
        C:\\Target\\INV-001 (2).pdf, etc., ensuring no collision.
        """
        stem = target_path.stem
        suffix = target_path.suffix
        parent = target_path.parent

        counter = 1
        while True:
            candidate = parent / f"{stem} ({counter}){suffix}"
            if not candidate.exists():
                return candidate
            counter += 1
