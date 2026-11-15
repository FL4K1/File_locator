import os
from pathlib import Path
from typing import List, Optional

from app.domain.enums import SyncStatus
from app.domain.exceptions import RootDirectoryError
from app.domain.interfaces import IRootRepository
from app.domain.models import RootDirectory
from app.infrastructure.filesystem.file_identity import get_volume_info
from app.infrastructure.filesystem.path_utils import normalize_path
from app.infrastructure.logging.logger import get_logger

logger = get_logger("root_management_service")


class RootManagementService:
    def __init__(self, root_repo: IRootRepository):
        self.root_repo = root_repo

    def add_root(self, path_str: str, display_name: Optional[str] = None) -> RootDirectory:
        norm_path = normalize_path(path_str)

        if not os.path.exists(norm_path):
            raise RootDirectoryError(f"Directory '{norm_path}' does not exist.")

        if not os.path.isdir(norm_path):
            raise RootDirectoryError(f"Path '{norm_path}' is not a directory.")

        existing = self.root_repo.get_root_by_path(norm_path)
        if existing:
            raise RootDirectoryError(f"Directory '{norm_path}' is already configured (Root #{existing.id}).")

        fs_type, vol_id = get_volume_info(norm_path)
        name = display_name or os.path.basename(norm_path) or norm_path

        root = RootDirectory(
            id=None,
            absolute_path=norm_path,
            display_name=name,
            filesystem_type=fs_type,
            volume_identity=vol_id,
            enabled=True,
            synchronization_status=SyncStatus.IDLE.value,
        )

        root_id = self.root_repo.add_root(root)
        root.id = root_id
        logger.info(f"Registered new root #{root_id}: '{norm_path}' ({fs_type}, {vol_id})")
        return root

    def remove_root(self, root_id: int) -> None:
        root = self.root_repo.get_root(root_id)
        if not root:
            return
        self.root_repo.delete_root(root_id)
        logger.info(f"Removed root #{root_id}: '{root.absolute_path}'")

    def toggle_root_enabled(self, root_id: int, enabled: bool) -> None:
        root = self.root_repo.get_root(root_id)
        if not root:
            return
        root.enabled = enabled
        self.root_repo.update_root(root)
        logger.info(f"Root #{root_id} enabled state set to {enabled}")

    def get_all_roots(self) -> List[RootDirectory]:
        return self.root_repo.get_all_roots()
