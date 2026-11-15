import queue
import threading
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from app.infrastructure.logging.logger import get_logger

logger = get_logger("event_processor")


@dataclass
class DebouncedEvent:
    event_type: str  # 'created', 'modified', 'deleted', 'moved'
    src_path: str
    dest_path: Optional[str] = None
    is_directory: bool = False
    timestamp: float = 0.0


class EventDebouncer:
    """
    Coalesces rapid-fire filesystem events on the same path within a debounce window (default 300ms).
    Prevents redundant database transactions during multi-step file writes or copy operations.
    """

    def __init__(self, debounce_window_sec: float = 0.3):
        self.debounce_window_sec = debounce_window_sec
        self._lock = threading.Lock()
        self._pending_events: Dict[str, DebouncedEvent] = {}

    def push(self, event_type: str, src_path: str, dest_path: Optional[str] = None, is_directory: bool = False) -> None:
        now = time.time()
        with self._lock:
            # If moved, track dest_path
            key = dest_path if dest_path else src_path

            # Coalesce: if an event is already pending for this key, keep the most meaningful state
            if key in self._pending_events:
                existing = self._pending_events[key]
                if event_type == "deleted" and existing.event_type == "created":
                    # Created then deleted immediately -> cancel both
                    del self._pending_events[key]
                    return
                elif event_type == "modified" and existing.event_type == "created":
                    # Keep as created, update timestamp
                    existing.timestamp = now
                    return
            self._pending_events[key] = DebouncedEvent(
                event_type=event_type,
                src_path=src_path,
                dest_path=dest_path,
                is_directory=is_directory,
                timestamp=now,
            )

    def extract_ready_events(self) -> List[DebouncedEvent]:
        """Extract events whose debounce window has elapsed."""
        now = time.time()
        ready: List[DebouncedEvent] = []
        with self._lock:
            to_remove = []
            for path, ev in self._pending_events.items():
                if now - ev.timestamp >= self.debounce_window_sec:
                    ready.append(ev)
                    to_remove.append(path)
            for path in to_remove:
                del self._pending_events[path]
        return ready
