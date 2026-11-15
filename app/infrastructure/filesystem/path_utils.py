import ctypes
import os
import sys
import unicodedata
from pathlib import Path
from typing import Optional, Tuple

_GetLongPathNameW = None
if sys.platform == "win32":
    try:
        from ctypes import wintypes
        _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _GetLongPathNameW = _kernel32.GetLongPathNameW
        _GetLongPathNameW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
        _GetLongPathNameW.restype = wintypes.DWORD
    except Exception:
        _GetLongPathNameW = None


def get_canonical_windows_path(path_str: str) -> str:
    """
    Convert 8.3 short paths to long canonical paths on Windows using GetLongPathNameW.
    Walks up ancestor segments for non-existent, deleted, or newly staged paths.
    """
    if sys.platform != "win32" or not _GetLongPathNameW:
        try:
            return str(Path(path_str).resolve())
        except Exception:
            return os.path.abspath(path_str)

    clean_path = os.path.abspath(path_str)
    buf = ctypes.create_unicode_buffer(2048)
    res = _GetLongPathNameW(clean_path, buf, 2048)
    if res > 0 and res < 2048:
        return buf.value

    # If path does not exist on disk, resolve existing ancestor and append remaining tail
    parts = []
    curr = clean_path
    while curr:
        res = _GetLongPathNameW(curr, buf, 2048)
        if res > 0 and res < 2048:
            base = buf.value
            return os.path.join(base, *reversed(parts)) if parts else base
        parent, tail = os.path.split(curr)
        if not tail or parent == curr:
            break
        parts.append(tail)
        curr = parent

    try:
        return str(Path(path_str).resolve())
    except Exception:
        return os.path.abspath(path_str)


def normalize_path(path_str: str) -> str:
    """Normalize a path to a consistent canonical representation."""
    if sys.platform == "win32":
        return get_canonical_windows_path(path_str)
    return str(Path(path_str).resolve())


def is_same_or_child_path(parent_path: str, candidate_path: str) -> bool:
    """
    Check if candidate_path is the parent_path or directly nested inside it.
    Prevents sibling directory confusion (e.g. 'C:\\Invoices_Archive' must NOT
    match parent 'C:\\Invoices').
    """
    p_norm = os.path.normcase(normalize_path(parent_path)).rstrip("\\/")
    c_norm = os.path.normcase(normalize_path(candidate_path)).rstrip("\\/")

    if p_norm == c_norm:
        return True
    return c_norm.startswith(p_norm + "\\") or c_norm.startswith(p_norm + "/")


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
