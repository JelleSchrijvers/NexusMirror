"""Open a camera and keep only its newest frame.

Shared by the camera source and tools/measure_tracking.py. OpenCV is passed in,
so importing this module works without it. Frames stay in memory.
"""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Callable
from typing import Any

FRAME_WIDTH = 640
FRAME_HEIGHT = 480
FIRST_FRAME_TIMEOUT = 5.0
STALL_TIMEOUT = 3.0
CLOSE_TIMEOUT = 2.0
# A camera that is still opening holds nothing to release yet, and it cannot be
# interrupted, so there is no point in waiting long for it.
CLOSE_TIMEOUT_WHILE_OPENING = 1.0
LOCK_TIMEOUT = 10.0


class CameraError(Exception):
    """The camera could not be used."""


class CameraOpenError(CameraError):
    def __init__(self, index: int, problem: str) -> None:
        super().__init__(f"Camera {index} {problem}.")
        self.index = index
        self.problem = problem


class CameraStalledError(CameraError):
    def __init__(self) -> None:
        super().__init__(
            "The camera stopped giving frames. Is it unplugged or in use "
            "by another app?"
        )


def open_camera(
    cv2: Any,
    index: int,
    width: int = FRAME_WIDTH,
    height: int = FRAME_HEIGHT,
    cancelled: threading.Event | None = None,
) -> tuple[Any, Any, str]:
    """Return (capture, first frame, backend name); DirectShow first on Windows."""
    cancelled = cancelled or threading.Event()
    backends = [("default backend", cv2.CAP_ANY)]
    if sys.platform == "win32":
        backends.insert(0, ("DirectShow", cv2.CAP_DSHOW))
    opened_without_frames = False
    for name, backend in backends:
        if cancelled.is_set():
            break
        capture = cv2.VideoCapture(index, backend)
        keep = False
        try:
            if not capture.isOpened():
                continue
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            deadline = time.perf_counter() + FIRST_FRAME_TIMEOUT
            while time.perf_counter() < deadline and not cancelled.is_set():
                ok, frame = capture.read()
                if ok:
                    keep = True
                    return capture, frame, name
                time.sleep(0.05)
            opened_without_frames = True
        finally:
            if not keep:
                capture.release()
    problem = "gives no frames" if opened_without_frames else "cannot be opened"
    raise CameraOpenError(index, problem)


class FrameGrabber:
    """Reads the camera in a thread and keeps only the newest frame.

    Without this, frames queue up while MediaPipe is busy and we would process
    old images. CAP_PROP_BUFFERSIZE is not used because DirectShow ignores it.

    The same thread opens, reads and releases the camera: releasing from another
    thread while read() is running can crash OpenCV, and on Windows a camera is
    tied to the thread that opened it.
    """

    def __init__(
        self,
        open_capture: Callable[[threading.Event], Any],
        stall_timeout: float = STALL_TIMEOUT,
        device_lock: threading.Lock | None = None,
    ) -> None:
        """`open_capture` gets an event that is set once the camera is not wanted.

        `device_lock` is held from opening until release, so that a camera still
        being released by an earlier grabber is not opened a second time.
        """
        self._open_capture = open_capture
        self._stall_timeout = stall_timeout
        self._device_lock = device_lock
        self._frame: Any = None
        self._error: BaseException | None = None
        self._opened = threading.Event()
        self._stop = threading.Event()
        self._new_frame = threading.Condition()
        self.last_time = time.perf_counter()
        self.count = 0
        self._thread = threading.Thread(
            target=self._run, name="camera-grabber", daemon=True
        )
        self._thread.start()

    def _run(self) -> None:
        locked = False
        try:
            if self._device_lock is not None:
                locked = self._lock_device(self._device_lock)
                if not locked:
                    return
            capture = self._open_capture(self._stop)
            try:
                self.last_time = time.perf_counter()
                self._opened.set()
                self._read(capture)
            finally:
                capture.release()
        except BaseException as error:  # handed to the thread that waits for frames
            with self._new_frame:
                self._error = error
                self._new_frame.notify_all()
        finally:
            if locked:
                self._device_lock.release()

    def _lock_device(self, lock: threading.Lock) -> bool:
        deadline = time.perf_counter() + LOCK_TIMEOUT
        while not self._stop.is_set():
            if lock.acquire(timeout=0.1):
                return True
            if time.perf_counter() > deadline:
                raise CameraError("The previous camera was never released")
        return False

    def _read(self, capture: Any) -> None:
        while not self._stop.is_set():
            ok, frame = capture.read()
            if not ok:
                time.sleep(0.01)
                continue
            with self._new_frame:
                self._frame = frame
                self.count += 1
                self.last_time = time.perf_counter()
                self._new_frame.notify_all()

    def wait_newer(self, seen: int) -> tuple[int, Any] | None:
        """The newest frame after number `seen`, or None if none arrived yet.

        Raises whatever stopped the camera thread, or CameraStalledError.
        """
        with self._new_frame:
            # Short timeout so that Ctrl+C is noticed on Windows.
            if self._new_frame.wait_for(
                lambda: self.count > seen or self._error is not None, timeout=0.1
            ):
                if self._error is not None:
                    raise self._error
                return self.count, self._frame
        if (
            self._opened.is_set()
            and time.perf_counter() - self.last_time > self._stall_timeout
        ):
            raise CameraStalledError
        return None

    def close(self) -> None:
        self._stop.set()
        self._thread.join(
            CLOSE_TIMEOUT if self._opened.is_set() else CLOSE_TIMEOUT_WHILE_OPENING
        )
