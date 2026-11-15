import time
import pytest

from app.infrastructure.synchronization.event_processor import EventDebouncer


def test_debouncer_coalesces_rapid_events():
    debouncer = EventDebouncer(debounce_window_sec=0.1)

    # Rapid modifications to same file
    debouncer.push("modified", "C:\\Invoices\\inv1.pdf")
    debouncer.push("modified", "C:\\Invoices\\inv1.pdf")
    debouncer.push("modified", "C:\\Invoices\\inv1.pdf")

    # Immediate extraction should yield nothing (within 100ms window)
    ready = debouncer.extract_ready_events()
    assert len(ready) == 0

    # Sleep past debounce window
    time.sleep(0.12)
    ready = debouncer.extract_ready_events()
    # Should coalesce into a single event
    assert len(ready) == 1
    assert ready[0].src_path == "C:\\Invoices\\inv1.pdf"
    assert ready[0].event_type == "modified"


def test_debouncer_cancels_create_then_delete():
    debouncer = EventDebouncer(debounce_window_sec=0.1)

    # Temporary file created then deleted immediately
    debouncer.push("created", "C:\\Invoices\\temp.pdf")
    debouncer.push("deleted", "C:\\Invoices\\temp.pdf")

    time.sleep(0.12)
    ready = debouncer.extract_ready_events()
    assert len(ready) == 0
