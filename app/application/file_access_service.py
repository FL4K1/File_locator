import os
import subprocess
import sys
from pathlib import Path
from typing import Optional, Tuple

from app.domain.exceptions import FileAccessError
from app.infrastructure.logging.logger import get_logger

logger = get_logger("file_access_service")


class FileAccessService:
    @staticmethod
    def file_exists(path_str: str) -> bool:
        return os.path.isfile(path_str)

    @staticmethod
    def reveal_in_explorer(path_str: str) -> Tuple[bool, str]:
        """
        Reveal file in Windows Explorer with the file selected.
        Safely uses subprocess without shell=True to avoid command injection.
        """
        norm_path = os.path.normpath(path_str)
        if not os.path.exists(norm_path):
            return False, f"File not found on disk: {norm_path}"

        try:
            if sys.platform == "win32":
                # Parameterized invocation of explorer.exe /select,"<path>"
                subprocess.Popen(["explorer.exe", f"/select,{norm_path}"])
                return True, "Revealed in Explorer"
            else:
                # Fallback for non-Windows dev environments
                subprocess.Popen(["xdg-open", os.path.dirname(norm_path)])
                return True, "Revealed folder"
        except Exception as e:
            logger.error(f"Failed to reveal file '{norm_path}': {e}")
            return False, str(e)

    @staticmethod
    def open_file_with_default_app(path_str: str) -> Tuple[bool, str]:
        """
        Open the file using its default Windows application (e.g. Adobe Acrobat / Excel).
        """
        norm_path = os.path.normpath(path_str)
        if not os.path.isfile(norm_path):
            return False, f"File does not exist: {norm_path}"

        try:
            if sys.platform == "win32":
                os.startfile(norm_path)
                return True, "File opened"
            else:
                subprocess.Popen(["xdg-open", norm_path])
                return True, "File opened"
        except Exception as e:
            logger.error(f"Failed to open file '{norm_path}': {e}")
            return False, str(e)

    @staticmethod
    def get_copy_text(path_str: str) -> str:
        return os.path.normpath(path_str)
