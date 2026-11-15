import os
import sys
from pathlib import Path
from typing import Callable, Dict, Optional, Set

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from app.domain.enums import SupportedExtension
from app.infrastructure.logging.logger import get_logger
from app.infrastructure.synchronization.event_processor import EventDebouncer

logger = get_logger("watcher")

ERROR_NOTIFY_ENUM_DIR = 1022

# Explicitly hook Windows WinAPI DirectoryChangeReader to handle ERROR_NOTIFY_ENUM_DIR buffer overflows
try:
    from watchdog.observers import winapi
    _orig_winapi_run_inner = winapi.DirectoryChangeReader._run_inner

    def _hardened_winapi_run_inner(self, handle, event_buffer, nbytes):
        try:
            _orig_winapi_run_inner(self, handle, event_buffer, nbytes)
        except OSError as e:
            if getattr(e, "winerror", None) == ERROR_NOTIFY_ENUM_DIR:
                logger.error(
                    f"Windows notification buffer overflow (ERROR_NOTIFY_ENUM_DIR=1022) on '{self._path}'. "
                    f"Kernel notification buffer overflowed; triggering automatic root reconciliation."
                )
                if hasattr(self, "_overflow_callback") and self._overflow_callback:
                    try:
                        self._overflow_callback(self._path)
                    except Exception as cb_err:
                        logger.error(f"Error executing overflow callback: {cb_err}")
                return
            raise

    winapi.DirectoryChangeReader._run_inner = _hardened_winapi_run_inner
except (ImportError, AttributeError):
    pass


class InvoiceFileEventHandler(FileSystemEventHandler):
    def __init__(
        self,
        root_id: int,
        root_path: str,
        debouncer: EventDebouncer,
        supported_extensions: Set[str],
    ):
        super().__init__()
        self.root_id = root_id
        self.root_path = root_path
        self.debouncer = debouncer
        self.supported_extensions = {ext.lower() for ext in supported_extensions}

    def _is_relevant(self, path: str, is_dir: bool) -> bool:
        if is_dir:
            return True
        _, ext = os.path.splitext(path.lower())
        return ext in self.supported_extensions

    def on_created(self, event: FileSystemEvent) -> None:
        if self._is_relevant(event.src_path, event.is_directory):
            self.debouncer.push("created", event.src_path, is_directory=event.is_directory)

    def on_modified(self, event: FileSystemEvent) -> None:
        if self._is_relevant(event.src_path, event.is_directory):
            self.debouncer.push("modified", event.src_path, is_directory=event.is_directory)

    def on_deleted(self, event: FileSystemEvent) -> None:
        if self._is_relevant(event.src_path, event.is_directory):
            self.debouncer.push("deleted", event.src_path, is_directory=event.is_directory)

    def on_moved(self, event: FileSystemEvent) -> None:
        dest = getattr(event, "dest_path", None)
        src_relevant = self._is_relevant(event.src_path, event.is_directory)
        dest_relevant = dest and self._is_relevant(dest, event.is_directory)
        if src_relevant or dest_relevant:
            self.debouncer.push(
                "moved",
                src_path=event.src_path,
                dest_path=dest,
                is_directory=event.is_directory,
            )


class FilesystemWatcherManager:
    """
    Manages active Watchdog observer and monitored roots.
    """

    def __init__(
        self,
        debouncer: EventDebouncer,
        supported_extensions: Optional[Set[str]] = None,
        error_callback: Optional[Callable[[int, str], None]] = None,
    ):
        self.debouncer = debouncer
        self.supported_extensions = supported_extensions or SupportedExtension.all_extensions()
        self.error_callback = error_callback
        self.observer: Optional[Observer] = None
        self._watches: Dict[int, object] = {}  # root_id -> watch handle

    def is_healthy(self) -> bool:
        return self.observer is not None and self.observer.is_alive()

    def start(self) -> None:
        if self.observer is None:
            self.observer = Observer()
            self.observer.daemon = True
            self.observer.start()
            logger.info("Filesystem watchdog observer started")

    def stop(self) -> None:
        if self.observer:
            self.observer.stop()
            self.observer.join(timeout=3.0)
            self.observer = None
            self._watches.clear()
            logger.info("Filesystem watchdog observer stopped")

    def watch_root(self, root_id: int, root_path: str) -> bool:
        if not os.path.isdir(root_path):
            logger.warning(f"Cannot watch non-existent root path: {root_path}")
            return False

        self.start()
        self.unwatch_root(root_id)

        try:
            handler = InvoiceFileEventHandler(
                root_id=root_id,
                root_path=root_path,
                debouncer=self.debouncer,
                supported_extensions=self.supported_extensions,
            )
            watch = self.observer.schedule(handler, path=root_path, recursive=True)
            self._watches[root_id] = watch

            # Attach overflow callback to WinAPI reader if present
            emitter = getattr(self.observer, "_emitter_for_watch", {}).get(watch)
            if emitter:
                reader = getattr(emitter, "_reader", None)
                if reader:
                    reader._overflow_callback = lambda p: self._handle_overflow(root_id, p)

            logger.info(f"Scheduled Watchdog monitor for root {root_id}: '{root_path}'")
            return True
        except Exception as e:
            logger.error(f"Failed to watch root {root_path}: {e}")
            return False

    def _handle_overflow(self, root_id: int, path: str) -> None:
        logger.warning(f"Buffer overflow callback received for root #{root_id} at '{path}'")
        if self.error_callback:
            try:
                self.error_callback(root_id, f"ERROR_NOTIFY_ENUM_DIR buffer overflow on {path}")
            except Exception as e:
                logger.error(f"Error invoking watcher error callback: {e}")

    def check_watches_health(self) -> Dict[int, bool]:
        """
        Verify that each root watch's emitter and reader threads are alive.
        """
        status: Dict[int, bool] = {}
        if not self.observer or not self.observer.is_alive():
            for rid in self._watches:
                status[rid] = False
                if self.error_callback:
                    self.error_callback(rid, "Watchdog observer is not running or stopped")
            return status

        emitter_map = getattr(self.observer, "_emitter_for_watch", {})
        for root_id, watch in list(self._watches.items()):
            emitter = emitter_map.get(watch)
            healthy = True
            if not emitter or not emitter.is_alive():
                healthy = False
            else:
                reader = getattr(emitter, "_reader", None)
                if reader:
                    r_thread = getattr(reader, "_reader_thread", None)
                    if r_thread and not r_thread.is_alive():
                        healthy = False
            status[root_id] = healthy
            if not healthy and self.error_callback:
                self.error_callback(root_id, "Watchdog emitter/reader thread died")
        return status

    def unwatch_root(self, root_id: int) -> None:
        if root_id in self._watches and self.observer:
            try:
                self.observer.unschedule(self._watches[root_id])
                logger.info(f"Unscheduled watch for root {root_id}")
            except Exception as e:
                logger.debug(f"Error unscheduling root {root_id}: {e}")
            del self._watches[root_id]
