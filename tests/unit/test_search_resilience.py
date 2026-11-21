import pytest

from app.domain.enums import MatchType, SearchMode
from app.domain.models import IndexedFile, RootDirectory, SearchQuery
from app.infrastructure.database.connection import DatabaseConnectionManager, DatabaseWriter
from app.infrastructure.database.repositories import SqliteFileRepository, SqliteRootRepository


@pytest.fixture
def repo(tmp_path):
    db_file = tmp_path / "test_search.db"
    mgr = DatabaseConnectionManager(db_file)
    writer = DatabaseWriter(mgr)
    writer.start()

    root_repo = SqliteRootRepository(mgr, writer)
    file_repo = SqliteFileRepository(mgr, writer)

    root = RootDirectory(
        id=None,
        absolute_path=str(tmp_path),
        display_name="TestRoot",
        filesystem_type="NTFS",
        volume_identity="1",
        enabled=True,
        synchronization_status="VERIFIED",
    )
    root_id = root_repo.add_root(root)

    sample_files = [
        IndexedFile(
            id=None,
            root_id=root_id,
            filename="EE Mid Sem Oct 2025.pdf",
            normalized_filename="ee mid sem oct 2025.pdf",
            normalized_stem="ee mid sem oct 2025",
            extension=".pdf",
            relative_path="EE Mid Sem Oct 2025.pdf",
            file_size=1024,
            modified_at_ns=1000000,
        ),
        IndexedFile(
            id=None,
            root_id=root_id,
            filename="complete notes DCN.pdf",
            normalized_filename="complete notes dcn.pdf",
            normalized_stem="complete notes dcn",
            extension=".pdf",
            relative_path="complete notes DCN.pdf",
            file_size=2048,
            modified_at_ns=1000000,
        ),
    ]
    file_repo.batch_upsert(sample_files)

    yield file_repo
    writer.stop()


def test_token_and_typo_resilient_search(repo):
    # 1. Exact stem search
    q1 = SearchQuery(raw_query="EE Mid Sem Oct 2025", normalized_term="ee mid sem oct 2025", mode=SearchMode.ALL)
    r1 = repo.search(q1)
    assert len(r1) == 1
    assert r1[0].filename == "EE Mid Sem Oct 2025.pdf"
    assert r1[0].match_type == MatchType.EXACT_STEM

    # 2. Multi-token non-contiguous search ("Mid Sem 2025")
    q2 = SearchQuery(raw_query="Mid Sem 2025", normalized_term="mid sem 2025", mode=SearchMode.ALL)
    r2 = repo.search(q2)
    assert len(r2) == 1
    assert r2[0].filename == "EE Mid Sem Oct 2025.pdf"

    # 3. Resilient typo search ("FF Mid Sem Oct 2025" where "FF" is a typo for "EE")
    q3 = SearchQuery(raw_query="FF Mid Sem Oct 2025", normalized_term="ff mid sem oct 2025", mode=SearchMode.ALL)
    r3 = repo.search(q3)
    assert len(r3) == 1
    assert r3[0].filename == "EE Mid Sem Oct 2025.pdf"

    # 4. Partial keywords ("notes DCN")
    q4 = SearchQuery(raw_query="notes DCN", normalized_term="notes dcn", mode=SearchMode.ALL)
    r4 = repo.search(q4)
    assert len(r4) == 1
    assert r4[0].filename == "complete notes DCN.pdf"
