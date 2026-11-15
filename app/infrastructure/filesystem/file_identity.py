import os
import sys
from typing import Optional, Tuple


def get_file_identity(entry: os.DirEntry) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract (volume_id, file_id) where reliably available.
    On Windows, this uses st_dev / st_ino from DirEntry stat if populated.
    """
    try:
        stat_res = entry.stat(follow_symlinks=False)
        volume_id = str(getattr(stat_res, "st_dev", ""))
        file_id = str(getattr(stat_res, "st_ino", ""))
        return volume_id or None, file_id or None
    except Exception:
        return None, None


def is_reparse_point_or_symlink(entry: os.DirEntry) -> bool:
    """
    Detect if an entry is a symbolic link, directory junction, or reparse point.
    """
    try:
        if entry.is_symlink():
            return True
        if sys.platform == "win32":
            stat_res = entry.stat(follow_symlinks=False)
            attrs = getattr(stat_res, "st_file_attributes", 0)
            # FILE_ATTRIBUTE_REPARSE_POINT = 0x400
            if attrs & 0x400:
                return True
    except Exception:
        # If error reading attributes, treat as unsafe to follow
        return True
    return False


def get_volume_info(path_str: str) -> Tuple[str, Optional[str]]:
    """
    Get filesystem type (e.g. NTFS, FAT32) and volume serial number for a root directory.
    """
    if sys.platform != "win32":
        return "POSIX", None

    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        root_path = os.path.splitdrive(os.path.abspath(path_str))[0] + "\\"

        volume_name_buffer = ctypes.create_unicode_buffer(1024)
        fs_name_buffer = ctypes.create_unicode_buffer(1024)
        serial_number = wintypes.DWORD()
        max_component_len = wintypes.DWORD()
        fs_flags = wintypes.DWORD()

        res = kernel32.GetVolumeInformationW(
            ctypes.c_wchar_p(root_path),
            volume_name_buffer,
            ctypes.sizeof(volume_name_buffer),
            ctypes.byref(serial_number),
            ctypes.byref(max_component_len),
            ctypes.byref(fs_flags),
            fs_name_buffer,
            ctypes.sizeof(fs_name_buffer),
        )
        if res:
            fs_type = fs_name_buffer.value or "NTFS"
            vol_id = hex(serial_number.value).upper()
            return fs_type, vol_id
    except Exception:
        pass

    return "NTFS", None
