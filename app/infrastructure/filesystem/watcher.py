import os
from pathlib import Path
from typing import Callable, Dict, Optional, Set

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from app.domain.enums import SupportedExtension
from app.infrastructure.logging.logger import get_logger
from app.infrastructure.synchronization.event_processor import EventDebouncer

logger = get_logger("watcher")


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
            logger.info(f"Scheduled Watchdog monitor for root {root_id}: '{root_path}'")
            return True
        except Exception as e:
            logger.error(f"Failed to watch root {root_path}: {e}")
            return False

    def unwatch_root(self, root_id: int) -> None:
        if root_id in self._watches and self.observer:
            try:
                self.observer.unschedule(self._watches[root_id])
                logger.info(f"Unscheduled watch for root {root_id}")
            except Exception as e:
                logger.debug(f"Error unscheduling root {root_id}: {e}")
            del self._watches[root_id]
