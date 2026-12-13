"""Qt worker wrapper with cooperative cancellation for long-running jobs."""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot

logger = logging.getLogger(__name__)


class ProgressReporter:
    """Callable progress sink that also exposes a thread-safe cancel check."""

    def __init__(self, emit: Callable[[int, int], None], cancel_event: threading.Event) -> None:
        self._emit = emit
        self._cancel_event = cancel_event

    def __call__(self, current: int, total: int) -> None:
        self._emit(current, total)

    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()


class JobWorker(QObject):
    """Run a callable away from the GUI thread and report progress/results."""

    progress = Signal(int, int)
    completed = Signal(object)
    failed = Signal(str)
    cancelled = Signal()
    finished = Signal()

    def __init__(self, operation: Callable[[Callable[[int, int], None]], Any]) -> None:
        super().__init__()
        self.operation = operation
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    @Slot()
    def run(self) -> None:
        reporter = ProgressReporter(self.progress.emit, self._cancel_event)
        try:
            result = self.operation(reporter)
            if reporter.is_cancelled():
                self.cancelled.emit()
            else:
                self.completed.emit(result)
        except InterruptedError:
            self.cancelled.emit()
        except Exception as exc:
            if reporter.is_cancelled():
                self.cancelled.emit()
            else:
                logger.exception("Background job failed")
                self.failed.emit(str(exc))
        finally:
            self.finished.emit()
