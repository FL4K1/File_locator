class InvoiceLocatorError(Exception):
    """Base exception for all Invoice Locator errors."""
    pass


class ConfigurationError(InvoiceLocatorError):
    """Raised when configuration is invalid or missing."""
    pass


class DatabaseError(InvoiceLocatorError):
    """Raised when database operations fail."""
    pass


class RootDirectoryError(InvoiceLocatorError):
    """Raised when a root directory is invalid, missing, or inaccessible."""
    pass


class InaccessibleDirectoryError(RootDirectoryError):
    """Raised when permissions prevent reading a directory."""
    pass


class FileAccessError(InvoiceLocatorError):
    """Raised when revealing, launching, or accessing a physical file fails."""
    pass


class ScanInterruptedError(InvoiceLocatorError):
    """Raised when a scan run is prematurely cancelled or aborted."""
    pass


class SynchronizationError(InvoiceLocatorError):
    """Raised when the filesystem event watcher or reconciler encounters an error."""
    pass
