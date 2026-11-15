from abc import ABC, abstractmethod
from typing import Callable, Iterable, List, Optional

from app.domain.models import IndexedFile, RootDirectory, ScanProgress, ScanRun, SearchQuery, SearchResult


class IRootRepository(ABC):
    @abstractmethod
    def add_root(self, root: RootDirectory) -> int:
        pass

    @abstractmethod
    def get_root(self, root_id: int) -> Optional[RootDirectory]:
        pass

    @abstractmethod
    def get_root_by_path(self, absolute_path: str) -> Optional[RootDirectory]:
        pass

    @abstractmethod
    def get_all_roots(self) -> List[RootDirectory]:
        pass

    @abstractmethod
    def update_root(self, root: RootDirectory) -> None:
        pass

    @abstractmethod
    def delete_root(self, root_id: int) -> None:
        pass


class IFileRepository(ABC):
    @abstractmethod
    def batch_upsert(self, files: List[IndexedFile]) -> tuple[int, int]:
        """Returns (inserted_count, updated_count)."""
        pass

    @abstractmethod
    def search(self, query: SearchQuery) -> List[SearchResult]:
        pass

    @abstractmethod
    def get_file_by_id(self, file_id: int) -> Optional[IndexedFile]:
        pass

    @abstractmethod
    def get_file_by_path(self, root_id: int, relative_path: str) -> Optional[IndexedFile]:
        pass

    @abstractmethod
    def get_file_by_file_id(self, root_id: int, file_id: str) -> Optional[IndexedFile]:
        pass

    @abstractmethod
    def update_relative_paths_prefix(self, root_id: int, old_prefix: str, new_prefix: str) -> int:
        pass

    @abstractmethod
    def delete_by_relative_path_prefix(self, root_id: int, prefix: str) -> int:
        pass

    @abstractmethod
    def mark_all_files_status(self, root_id: int, status: str) -> None:
        pass

    @abstractmethod
    def mark_files_status(self, file_ids: List[int], status: str) -> None:
        pass

    @abstractmethod
    def delete_by_root_and_relpath(self, root_id: int, relative_path: str) -> bool:
        pass

    @abstractmethod
    def delete_missing_files_for_scan(self, root_id: int, scan_id: int) -> int:
        pass

    @abstractmethod
    def get_total_indexed_count(self) -> int:
        pass


class IScanRunRepository(ABC):
    @abstractmethod
    def create_scan_run(self, root_id: int) -> int:
        pass

    @abstractmethod
    def update_scan_run(self, scan_run: ScanRun) -> None:
        pass

    @abstractmethod
    def get_scan_run(self, scan_id: int) -> Optional[ScanRun]:
        pass

    @abstractmethod
    def get_latest_scan_for_root(self, root_id: int) -> Optional[ScanRun]:
        pass
