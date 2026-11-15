import pytest

from app.application.search_service import SearchService
from app.domain.enums import MatchType, SearchMode
from app.domain.models import IndexedFile, RootDirectory


def test_ranking_priority(root_repo, file_repo):
    root_id = root_repo.add_root(
        RootDirectory(
            id=None,
            absolute_path="C:\\Invoices",
            display_name="Invoices",
        )
    )

    # Insert files that should produce different match ranks for search term "INV-2026-001"
    files = [
        # 1. Contains match:
        IndexedFile(
            id=None,
            root_id=root_id,
            filename="OLD_INV-2026-001_ARCHIVED.pdf",
            normalized_filename="old_inv-2026-001_archived.pdf",
            normalized_stem="old_inv-2026-001_archived",
            extension=".pdf",
            relative_path="archive\\old_inv-2026-001_archived.pdf",
        ),
        # 2. Prefix match:
        IndexedFile(
            id=None,
            root_id=root_id,
            filename="INV-2026-001-SUPPLEMENT.pdf",
            normalized_filename="inv-2026-001-supplement.pdf",
            normalized_stem="inv-2026-001-supplement",
            extension=".pdf",
            relative_path="supplements\\inv-2026-001-supplement.pdf",
        ),
        # 3. Exact stem match:
        IndexedFile(
            id=None,
            root_id=root_id,
            filename="INV-2026-001.xlsx",
            normalized_filename="inv-2026-001.xlsx",
            normalized_stem="inv-2026-001",
            extension=".xlsx",
            relative_path="spreadsheets\\inv-2026-001.xlsx",
        ),
        # 4. Exact filename match:
        IndexedFile(
            id=None,
            root_id=root_id,
            filename="INV-2026-001.pdf",
            normalized_filename="inv-2026-001.pdf",
            normalized_stem="inv-2026-001",
            extension=".pdf",
            relative_path="pdfs\\inv-2026-001.pdf",
        ),
    ]

    file_repo.batch_upsert(files)

    service = SearchService(file_repo)

    # Search for "INV-2026-001.pdf" -> Rank 1 should be exact filename match
    results_fn = service.search("INV-2026-001.pdf")
    assert len(results_fn) > 0
    assert results_fn[0].match_type == MatchType.EXACT_FILENAME
    assert results_fn[0].filename == "INV-2026-001.pdf"

    # Search for "INV-2026-001" -> exact stem matches should be ranked first
    results_stem = service.search("INV-2026-001")
    assert len(results_stem) == 4
    # Top 2 should be exact stems (PDF and XLSX)
    assert results_stem[0].match_type == MatchType.EXACT_STEM
    assert results_stem[1].match_type == MatchType.EXACT_STEM

    # 3rd should be prefix match
    assert results_stem[2].match_type == MatchType.PREFIX
    assert results_stem[2].filename == "INV-2026-001-SUPPLEMENT.pdf"

    # 4th should be contains match
    assert results_stem[3].match_type == MatchType.CONTAINS
    assert results_stem[3].filename == "OLD_INV-2026-001_ARCHIVED.pdf"
