import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from app.domain.enums import FileStatus, SupportedExtension
from app.domain.interfaces import IFileRepository, IRootRepository
from app.domain.models import IndexedFile, RootDirectory
from app.infrastructure.filesystem.file_identity import get_file_identity
from app.infrastructure.filesystem.path_utils import (
    get_relative_path,
    normalize_filename_and_stem,
    normalize_path,
)
from app.infrastructure.logging.logger import get_logger
from app.infrastructure.synchronization.event_processor import DebouncedEvent

logger = get_logger("reconciliation")


class IncrementalReconciler:
    """
    Applies debounced filesystem events directly to the database.
    """

    def __init__(self, root_repo: IRootRepository, file_repo: IFileRepository):
        self.root_repo = root_repo
        self.file_repo = file_repo

    def process_event(self, event: DebouncedEvent) -> None:
        roots = self.root_repo.get_all_roots()
        active_roots = [r for r in roots if r.enabled and r.id is not None]

        if event.is_directory:
            self._handle_directory_event(event, active_roots)
            return

        if event.event_type in ("created", "modified"):
            self._handle_create_or_modify(event.src_path, active_roots)
        elif event.event_type == "deleted":
            self._handle_delete(event.src_path, active_roots)
        elif event.event_type == "moved":
            if event.src_path and event.dest_path:
                self._handle_file_move(event.src_path, event.dest_path, active_roots)
            elif event.src_path:
                self._handle_delete(event.src_path, active_roots)
            elif event.dest_path:
                self._handle_create_or_modify(event.dest_path, active_roots)

    def _handle_directory_event(self, event: DebouncedEvent, roots: List[RootDirectory]) -> None:
        if event.event_type == "deleted":
            src_root = self._find_matching_root(event.src_path, roots)
            if src_root and src_root.id is not None:
                rel_dir = get_relative_path(src_root.absolute_path, event.src_path)
                deleted_count = self.file_repo.delete_by_relative_path_prefix(src_root.id, rel_dir)
                logger.info(f"Directory deleted: removed {deleted_count} files under '{rel_dir}' in root #{src_root.id}")

        elif event.event_type == "created":
            dest_root = self._find_matching_root(event.src_path, roots)
            if dest_root and dest_root.id is not None and os.path.isdir(event.src_path):
                self._scan_and_upsert_directory(dest_root, event.src_path)

        elif event.event_type == "moved":
            src_root = self._find_matching_root(event.src_path, roots) if event.src_path else None
            dest_root = self._find_matching_root(event.dest_path, roots) if event.dest_path else None

            if src_root and dest_root and src_root.id == dest_root.id and src_root.id is not None:
                # Same root rename/move
                old_rel = get_relative_path(src_root.absolute_path, event.src_path)
                new_rel = get_relative_path(dest_root.absolute_path, event.dest_path)
                updated = self.file_repo.update_relative_paths_prefix(src_root.id, old_rel, new_rel)
                logger.info(f"Directory moved: updated {updated} files from '{old_rel}' to '{new_rel}' in root #{src_root.id}")
            else:
                if src_root and src_root.id is not None and event.src_path:
                    old_rel = get_relative_path(src_root.absolute_path, event.src_path)
                    self.file_repo.delete_by_relative_path_prefix(src_root.id, old_rel)
                if dest_root and dest_root.id is not None and event.dest_path and os.path.isdir(event.dest_path):
                    self._scan_and_upsert_directory(dest_root, event.dest_path)

    def _scan_and_upsert_directory(self, root: RootDirectory, dir_path: str) -> None:
        batch: List[IndexedFile] = []
        now_iso = datetime.now().isoformat()
        try:
            for root_dir, _, filenames in os.walk(dir_path):
                for fn in filenames:
                    _, ext = os.path.splitext(fn.lower())
                    if SupportedExtension.is_supported(ext):
                        full_p = os.path.join(root_dir, fn)
                        try:
                            stat_res = os.stat(full_p)
                            norm_fn, norm_stem, e = normalize_filename_and_stem(fn)
                            rel_p = get_relative_path(root.absolute_path, full_p)
                            mtime_ns = getattr(stat_res, "st_mtime_ns", int(stat_res.st_mtime * 1e9))
                            batch.append(
                                IndexedFile(
                                    id=None,
                                    root_id=root.id,
                                    filename=fn,
                                    normalized_filename=norm_fn,
                                    normalized_stem=norm_stem,
                                    extension=e,
                                    relative_path=rel_p,
                                    file_size=stat_res.st_size,
                                    modified_at_ns=mtime_ns,
                                    volume_id=None,
                                    file_id=None,
                                    status=FileStatus.AVAILABLE.value,
                                    indexed_at=now_iso,
                                    updated_at=now_iso,
                                )
                            )
                        except OSError:
                            continue
            if batch:
                self.file_repo.batch_upsert(batch)
                logger.info(f"Indexed {len(batch)} files from new/moved directory '{dir_path}'")
        except Exception as e:
            logger.warning(f"Error scanning directory '{dir_path}': {e}")

    def _handle_file_move(self, src_path: str, dest_path: str, roots: List[RootDirectory]) -> None:
        src_root = self._find_matching_root(src_path, roots)
        dest_root = self._find_matching_root(dest_path, roots)

        if src_root and src_root.id is not None:
            old_rel = get_relative_path(src_root.absolute_path, src_path)
            self.file_repo.delete_by_root_and_relpath(src_root.id, old_rel)

        if dest_root and dest_root.id is not None:
            self._handle_create_or_modify(dest_path, roots)

    def _find_matching_root(self, file_path: str, roots: List[RootDirectory]) -> Optional[RootDirectory]:
        norm_file = os.path.normcase(normalize_path(file_path))
        for r in roots:
            norm_root = os.path.normcase(normalize_path(r.absolute_path))
            if norm_file == norm_root or norm_file.startswith(norm_root + os.sep):
                return r
        return None

    def _handle_create_or_modify(self, path: str, roots: List[RootDirectory]) -> None:
        if not os.path.isfile(path):
            return

        _, ext = os.path.splitext(path.lower())
        if not SupportedExtension.is_supported(ext):
            return

        root = self._find_matching_root(path, roots)
        if not root or root.id is None:
            return

        try:
            stat_res = os.stat(path)
            filename = os.path.basename(path)
            norm_filename, norm_stem, ext = normalize_filename_and_stem(filename)
            rel_path = get_relative_path(root.absolute_path, path)

            mtime_ns = getattr(stat_res, "st_mtime_ns", int(stat_res.st_mtime * 1e9))
            now_iso = datetime.now().isoformat()

            vol_id = str(getattr(stat_res, "st_dev", "")) or None
            file_id = str(getattr(stat_res, "st_ino", "")) or None

            file_model = IndexedFile(
                id=None,
                root_id=root.id,
                filename=filename,
                normalized_filename=norm_filename,
                normalized_stem=norm_stem,
                extension=ext,
                relative_path=rel_path,
                file_size=stat_res.st_size,
                modified_at_ns=mtime_ns,
                volume_id=vol_id,
                file_id=file_id,
                last_seen_scan_id=None,
                status=FileStatus.AVAILABLE.value,
                indexed_at=now_iso,
                updated_at=now_iso,
            )

            self.file_repo.batch_upsert([file_model])
            logger.info(f"Synchronized file: {filename} in root {root.id}")
        except Exception as e:
            logger.warning(f"Error upserting file {path} during sync: {e}")

    def _handle_delete(self, path: str, roots: List[RootDirectory]) -> None:
        root = self._find_matching_root(path, roots)
        if not root or root.id is None:
            return

        rel_path = get_relative_path(root.absolute_path, path)
        self.file_repo.delete_by_root_and_relpath(root.id, rel_path)
        logger.info(f"Synchronized deleted file: {rel_path} in root {root.id}")
