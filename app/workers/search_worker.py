import time
from typing import List, Optional, Set

from PySide6.QtCore import QObject, QThread, Signal

from app.application.search_service import SearchService
from app.domain.enums import SearchMode
from app.domain.models import SearchResult
from app.infrastructure.logging.logger import get_logger

logger = get_logger("search_worker")


class SearchWorker(QObject):
    results_ready = Signal(int, list, float)  # (request_id, List[SearchResult], elapsed_ms)
    search_failed = Signal(int, str)  # (request_id, error_message)

    def __init__(
        self,
        search_service: SearchService,
        query: str,
        request_id: int = 0,
        mode: SearchMode = SearchMode.ALL,
        extension_filter: Optional[Set[str]] = None,
        limit: int = 150,
        offset: int = 0,
    ):
        super().__init__()
        self.search_service = search_service
        self.query = query
        self.request_id = request_id
        self.mode = mode
        self.extension_filter = extension_filter
        self.limit = limit
        self.offset = offset

    def run(self) -> None:
        try:
            start = time.perf_counter()
            results = self.search_service.search(
                raw_query=self.query,
                mode=self.mode,
                extension_filter=self.extension_filter,
                limit=self.limit,
                offset=self.offset,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            self.results_ready.emit(self.request_id, results, elapsed_ms)
        except Exception as e:
            logger.error(f"Search execution failed for query '{self.query}': {e}", exc_info=True)
            self.search_failed.emit(self.request_id, str(e))
