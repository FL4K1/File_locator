import pytest

from app.application.search_service import SearchService
from app.domain.enums import MatchType, SearchMode
from app.domain.models import IndexedFile, RootDirectory


def test_empty_and_whitespace_and_long_queries(root_repo, file_repo):
    search_service = SearchService(file_repo)

    assert search_service.search("") == []
    assert search_service.search("   ") == []
    assert search_service.search("\t\n") == []

    # Extremely long query
    long_q = "INV-" + "9" * 5000
    assert search_service.search(long_q) == []


def test_identical_invoice_in_five_folders(root_repo, file_repo):
    root_id = root_repo.add_root(
        RootDirectory(id=None, absolute_path="C:\\Invoices", display_name="Invoices")
    )

    folders = [f"Dept_{i}" for i in range(1, 6)]
    files = [
        IndexedFile(
            id=None,
            root_id=root_id,
            filename="INV-GLOBAL-999.pdf",
            normalized_filename="inv-global-999.pdf",
            normalized_stem="inv-global-999",
            extension=".pdf",
            relative_path=f"{folder}\\INV-GLOBAL-999.pdf",
            file_size=1024 * i,
        )
        for i, folder in enumerate(folders, 1)
    ]
    file_repo.batch_upsert(files)

    service = SearchService(file_repo)
    results = service.search("INV-GLOBAL-999")

    # All 5 duplicate instances across different folders MUST be preserved
    assert len(results) == 5
    returned_paths = {r.relative_path for r in results}
    for folder in folders:
        assert f"{folder}\\INV-GLOBAL-999.pdf" in returned_paths


def test_substring_containment_disambiguation(root_repo, file_repo):
    root_id = root_repo.add_root(
        RootDirectory(id=None, absolute_path="C:\\Invoices", display_name="Invoices")
    )

    files = [
        IndexedFile(
            id=None,
            root_id=root_id,
            filename="INV-10.pdf",
            normalized_filename="inv-10.pdf",
            normalized_stem="inv-10",
            extension=".pdf",
            relative_path="INV-10.pdf",
        ),
        IndexedFile(
            id=None,
            root_id=root_id,
            filename="INV-100.pdf",
            normalized_filename="inv-100.pdf",
            normalized_stem="inv-100",
            extension=".pdf",
            relative_path="INV-100.pdf",
        ),
        IndexedFile(
            id=None,
            root_id=root_id,
            filename="INV-1000.pdf",
            normalized_filename="inv-1000.pdf",
            normalized_stem="inv-1000",
            extension=".pdf",
            relative_path="INV-1000.pdf",
        ),
    ]
    file_repo.batch_upsert(files)

    service = SearchService(file_repo)

    # Search exact "INV-10"
    results = service.search("INV-10")
    # First match MUST be exact stem "INV-10"
    assert results[0].filename == "INV-10.pdf"
    assert results[0].match_type == MatchType.EXACT_STEM

    # In EXACT mode, only "INV-10.pdf" should be returned
    exact_only = service.search("INV-10", mode=SearchMode.EXACT)
    assert len(exact_only) == 1
    assert exact_only[0].filename == "INV-10.pdf"


def test_search_with_and_without_extension(root_repo, file_repo):
    root_id = root_repo.add_root(
        RootDirectory(id=None, absolute_path="C:\\Invoices", display_name="Invoices")
    )

    files = [
        IndexedFile(
            id=None,
            root_id=root_id,
            filename="BILL-2026-444.pdf",
            normalized_filename="bill-2026-444.pdf",
            normalized_stem="bill-2026-444",
            extension=".pdf",
            relative_path="BILL-2026-444.pdf",
        ),
        IndexedFile(
            id=None,
            root_id=root_id,
            filename="BILL-2026-444.xlsx",
            normalized_filename="bill-2026-444.xlsx",
            normalized_stem="bill-2026-444",
            extension=".xlsx",
            relative_path="BILL-2026-444.xlsx",
        ),
    ]
    file_repo.batch_upsert(files)

    service = SearchService(file_repo)

    # Search with extension "BILL-2026-444.pdf" -> should rank PDF first as exact filename
    res_ext = service.search("BILL-2026-444.pdf")
    assert res_ext[0].filename == "BILL-2026-444.pdf"
    assert res_ext[0].match_type == MatchType.EXACT_FILENAME

    # Search without extension "BILL-2026-444" -> should return both as exact stem
    res_stem = service.search("BILL-2026-444")
    assert len(res_stem) == 2
    for r in res_stem:
        assert r.match_type == MatchType.EXACT_STEM
