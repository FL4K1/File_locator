import pytest

from app.domain.enums import SupportedExtension
from app.infrastructure.filesystem.path_utils import normalize_filename_and_stem, normalize_path


def test_normalize_filename_and_stem_standard():
    filename = "INV-2026-001.pdf"
    norm_fn, norm_stem, ext = normalize_filename_and_stem(filename)

    assert norm_fn == "inv-2026-001.pdf"
    assert norm_stem == "inv-2026-001"
    assert ext == ".pdf"


def test_normalize_filename_mixed_case_and_whitespace():
    filename = "  Invoice_May_2026_Final.XLSX  "
    norm_fn, norm_stem, ext = normalize_filename_and_stem(filename)

    assert norm_fn == "invoice_may_2026_final.xlsx"
    assert norm_stem == "invoice_may_2026_final"
    assert ext == ".xlsx"


def test_normalize_preserves_special_punctuation():
    filename = "INV#2026-99_REV.2.PDF"
    norm_fn, norm_stem, ext = normalize_filename_and_stem(filename)

    assert norm_fn == "inv#2026-99_rev.2.pdf"
    assert norm_stem == "inv#2026-99_rev.2"
    assert ext == ".pdf"


def test_supported_extensions():
    assert SupportedExtension.is_supported(".pdf")
    assert SupportedExtension.is_supported(".PDF")
    assert SupportedExtension.is_supported(".xls")
    assert SupportedExtension.is_supported(".XLS")
    assert SupportedExtension.is_supported(".xlsx")
    assert SupportedExtension.is_supported(".XLSX")
    assert SupportedExtension.is_supported(".xlsm")
    assert SupportedExtension.is_supported(".XLSM")

    assert not SupportedExtension.is_supported(".docx")
    assert not SupportedExtension.is_supported(".txt")
    assert not SupportedExtension.is_supported(".csv")
