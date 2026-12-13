"""Small Qt worker wrapper for long-running application jobs."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot

logger = logging.getLogger(__name__)


class JobWorker(QObject):
    """Run a callable away from the GUI thread and report progress/results."""

    progress = Signal(int, int)
    completed = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, operation: Callable[[Callable[[int, int], None]], Any]) -> None:
        super().__init__()
        self.operation = operation

    @Slot()
    def run(self) -> None:
        try:
            result = self.operation(self.progress.emit)
            self.completed.emit(result)
        except Exception as exc:
            logger.exception("Background job failed")
            self.failed.emit(str(exc))
        finally:
            self.finished.emit()
