"""What a tracking source is, and the thread handling that every source shares."""

import logging
import queue
import threading
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Protocol

from app.schemas.tracking import CalibrationAction, ServerMessage, TrackingStatus

logger = logging.getLogger(__name__)

STOP_TIMEOUT_SECONDS = 3.0

# Safe to call from any thread.
Emit = Callable[[ServerMessage], None]


class TrackingSource(Protocol):
    """One run of hand tracking; a new instance is made for every start."""

    def start(self, camera: int, hands: int, emit: Emit) -> None:
        """Begin in an own thread and return without waiting for the camera."""

    def stop(self) -> None:
        """Idempotent; blocks until the thread ended or a timeout passed."""

    def command(self, action: CalibrationAction) -> bool:
        """Queue a calibration command without blocking; False: not supported."""


SourceFactory = Callable[[], TrackingSource]


class ThreadedTrackingSource(ABC):
    # A source that sets this must handle take_commands() in run().
    calibrates = False

    def __init__(self, stop_timeout: float = STOP_TIMEOUT_SECONDS) -> None:
        self._stop_timeout = stop_timeout
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None
        self._commands: queue.SimpleQueue[CalibrationAction] = queue.SimpleQueue()

    def command(self, action: CalibrationAction) -> bool:
        if self.calibrates:
            self._commands.put(action)
        return self.calibrates

    def take_commands(self) -> list[CalibrationAction]:
        """For run(): what arrived since the last call."""
        commands = []
        while not self._commands.empty():
            commands.append(self._commands.get())
        return commands

    @abstractmethod
    def run(
        self, camera: int, hands: int, emit: Emit, stopping: threading.Event
    ) -> None:
        """Runs in the source's thread until `stopping` is set.

        Emit status "active" once tracking works. Before returning early, emit
        status "error". Release the camera here, not in another thread. Never
        emit "off": the manager does that.
        """

    def start(self, camera: int, hands: int, emit: Emit) -> None:
        if self._thread is not None:
            raise RuntimeError("A tracking source can be started only once")
        self._thread = threading.Thread(
            target=self._run_safely,
            args=(camera, hands, emit),
            name="tracking-source",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        if self._thread is None:
            return
        self._thread.join(self._stop_timeout)
        if self._thread.is_alive():
            logger.warning(
                "Tracking thread still running after %.1f s", self._stop_timeout
            )

    def _run_safely(self, camera: int, hands: int, emit: Emit) -> None:
        reported_error = False

        def watched(message: ServerMessage) -> None:
            nonlocal reported_error
            if isinstance(message, TrackingStatus) and message.state == "error":
                reported_error = True
            emit(message)

        try:
            self.run(camera, hands, watched, self._stopping)
        except Exception:
            logger.exception("Tracking source failed")
        # Otherwise a source that died would look "active" forever.
        if not reported_error and not self._stopping.is_set():
            emit(
                TrackingStatus(state="error", error="tracking_failed", camera=camera)
            )
