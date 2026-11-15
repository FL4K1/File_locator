import unicodedata
from typing import List, Optional, Set

from app.domain.enums import MatchType, SearchMode, SupportedExtension
from app.domain.interfaces import IFileRepository
from app.domain.models import SearchQuery, SearchResult
from app.infrastructure.logging.logger import get_logger

logger = get_logger("search_service")


class SearchService:
    def __init__(self, file_repo: IFileRepository):
        self.file_repo = file_repo

    def search(
        self,
        raw_query: str,
        mode: SearchMode = SearchMode.ALL,
        extension_filter: Optional[Set[str]] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[SearchResult]:
        """
        Execute ranked search for invoices.
        """
        if not raw_query or not raw_query.strip():
            return []

        # 1. Deterministic normalization
        cleaned_term = unicodedata.normalize("NFC", raw_query.strip()).lower()

        query = SearchQuery(
            raw_query=raw_query,
            normalized_term=cleaned_term,
            mode=mode,
            extension_filter=extension_filter,
            limit=limit,
            offset=offset,
        )

        results = self.file_repo.search(query)

        # Filter by search mode if user selected a specific mode instead of ALL
        if mode == SearchMode.EXACT:
            results = [
                r for r in results
                if r.match_type in (MatchType.EXACT_FILENAME, MatchType.EXACT_STEM)
            ]
        elif mode == SearchMode.PREFIX:
            results = [
                r for r in results
                if r.match_type in (MatchType.EXACT_FILENAME, MatchType.EXACT_STEM, MatchType.PREFIX)
            ]

        return results

    def get_total_indexed(self) -> int:
        return self.file_repo.get_total_indexed_count()
