import os
import sys
import unicodedata
from pathlib import Path
from typing import Tuple


def normalize_path(path_str: str) -> str:
    """Normalize a path to a consistent canonical representation."""
    p = Path(path_str).resolve()
    return str(p)


def to_windows_long_path(path_str: str) -> str:
    r"""
    Ensure paths longer than 260 characters are prefixed with \\?\ on Windows.
    """
    if sys.platform != "win32":
        return path_str

    norm = os.path.normpath(path_str)
    if len(norm) >= 240 and not norm.startswith("\\\\?\\"):
        if norm.startswith("\\\\"):
            # UNC path: \\server\share -> \\?\UNC\server\share
            return "\\\\?\\UNC" + norm[1:]
        return "\\\\?\\" + norm
    return norm


def get_relative_path(root_path: str, target_path: str) -> str:
    """Compute relative path safely from root."""
    try:
        norm_root = normalize_path(root_path)
        norm_target = normalize_path(target_path)
        return os.path.relpath(norm_target, norm_root)
    except ValueError:
        # Fallback if different drive letters
        return os.path.normpath(target_path)


def normalize_filename_and_stem(filename: str) -> Tuple[str, str, str]:
    """
    Deterministic normalization:
    1. Unicode normalization (NFC).
    2. Surrounding whitespace trimming.
    3. Lowercase conversion for index matching.
    4. Exact extension extraction (e.g. '.pdf').
    5. Stem extraction.
    Returns: (normalized_filename, normalized_stem, lowercase_extension)
    """
    # 1. Unicode NFC
    cleaned = unicodedata.normalize("NFC", filename.strip())
    p = Path(cleaned)
    ext = p.suffix.lower()
    stem = p.stem.strip()

    normalized_filename = cleaned.lower()
    normalized_stem = stem.lower()

    return normalized_filename, normalized_stem, ext


def is_hidden_or_system(entry: os.DirEntry) -> bool:
    """
    Check if a DirEntry represents a hidden or system item.
    """
    name = entry.name
    if name.startswith("."):
        return True

    if sys.platform == "win32":
        try:
            # Check st_file_attributes if available on Windows DirEntry
            stat_res = entry.stat(follow_symlinks=False)
            attrs = getattr(stat_res, "st_file_attributes", 0)
            # FILE_ATTRIBUTE_HIDDEN = 0x2, FILE_ATTRIBUTE_SYSTEM = 0x4
            if attrs & (0x2 | 0x4):
                return True
        except Exception:
            pass
    return False
