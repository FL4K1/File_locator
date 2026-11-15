import pytest

from app.domain.enums import SearchMode
from app.domain.models import SearchQuery


def test_search_query_initialization():
    q = SearchQuery(raw_query="  INV-2026-001  ", normalized_term="inv-2026-001")
    assert q.raw_query == "  INV-2026-001  "
    assert q.normalized_term == "inv-2026-001"
    assert q.extension_filter is None
    assert q.limit == 100
    assert q.offset == 0


def test_search_query_with_extension_filter():
    q = SearchQuery(
        raw_query="INV-2026",
        normalized_term="inv-2026",
        extension_filter={".pdf"},
        limit=50,
    )
    assert q.extension_filter == {".pdf"}
    assert q.limit == 50
