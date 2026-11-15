import os
import sys
from abc import ABC, abstractmethod
from typing import Optional, Tuple

from app.infrastructure.logging.logger import get_logger

logger = get_logger("usn_provider")


class IWindowsChangeJournalProvider(ABC):
    @abstractmethod
    def is_available_for_path(self, path: str) -> bool:
        pass

    @abstractmethod
    def get_current_usn(self, volume_path: str) -> Optional[int]:
        pass


class WindowsUSNJournalProvider(IWindowsChangeJournalProvider):
    """
    Optional Windows NTFS USN Change Journal Provider.
    Implements feature detection: if NTFS journal is accessible without elevation,
    it can provide volume change checkpoints; otherwise it safely falls back to Watchdog
    and reconciliation scans without error or elevated privilege prompts.
    """

    def __init__(self):
        self._is_windows = sys.platform == "win32"

    def is_available_for_path(self, path: str) -> bool:
        if not self._is_windows:
            return False

        try:
            drive, _ = os.path.splitdrive(os.path.abspath(path))
            if not drive:
                return False

            # Test read access to volume handle
            import ctypes
            from ctypes import wintypes

            GENERIC_READ = 0x80000000
            FILE_SHARE_READ = 0x00000001
            FILE_SHARE_WRITE = 0x00000002
            OPEN_EXISTING = 3
            INVALID_HANDLE_VALUE = -1

            vol_path = f"\\\\.\\{drive}"
            handle = ctypes.windll.kernel32.CreateFileW(
                vol_path,
                GENERIC_READ,
                FILE_SHARE_READ | FILE_SHARE_WRITE,
                None,
                OPEN_EXISTING,
                0,
                None,
            )
            if handle == INVALID_HANDLE_VALUE:
                # Normal user accounts on standard Windows configurations typically do not
                # have volume direct handle access without elevation.
                # Safe fallback: return False.
                return False
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        except Exception:
            return False

    def get_current_usn(self, volume_path: str) -> Optional[int]:
        # If journal reading is not safely permitted, return None so reconciler handles it.
        return None
