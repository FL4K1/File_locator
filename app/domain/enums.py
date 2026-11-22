from enum import Enum, auto


class FileStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    MISSING = "MISSING"
    DELETED = "DELETED"
    UNVERIFIED = "UNVERIFIED"
    STALE = "STALE"


class ScanStatus(str, Enum):
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    INTERRUPTED = "INTERRUPTED"
    FAILED = "FAILED"


class SyncStatus(str, Enum):
    IDLE = "IDLE"
    SYNCING = "SYNCING"
    PAUSED = "PAUSED"
    NEEDS_RECONCILIATION = "NEEDS_RECONCILIATION"
    SYNC_PENDING = "SYNC_PENDING"
    VERIFIED = "VERIFIED"
    ERROR = "ERROR"


class SearchMode(str, Enum):
    ALL = "ALL"
    EXACT = "EXACT"
    PREFIX = "PREFIX"
    CONTAINS = "CONTAINS"


class MatchType(str, Enum):
    EXACT_FILENAME = "EXACT_FILENAME"
    EXACT_STEM = "EXACT_STEM"
    PREFIX = "PREFIX"
    CONTAINS = "CONTAINS"


class SupportedExtension(str, Enum):
    PDF = ".pdf"
    XLS = ".xls"
    XLSX = ".xlsx"
    XLSM = ".xlsm"

    @classmethod
    def all_extensions(cls) -> set[str]:
        return {item.value for item in cls}

    @classmethod
    def is_supported(cls, extension: str) -> bool:
        return extension.lower() in cls.all_extensions()


class ExtractionStatus(str, Enum):
    FOUND_COPIED = "✅ Found & Copied"
    PARTIAL_MATCH = "⚠️ Partial Match"
    NOT_FOUND = "❌ Not Found"
    FILE_ACCESS_ERROR = "⚠️ File Access Error"
    SKIPPED_FILTERED = "⚠️ Skipped (Filtered)"


class ConflictStrategy(str, Enum):
    RENAME = "RENAME"           # Append (1), (2) etc. to filename
    SKIP = "SKIP"               # Don't copy if target exists
    OVERWRITE = "OVERWRITE"     # Replace existing file in target

