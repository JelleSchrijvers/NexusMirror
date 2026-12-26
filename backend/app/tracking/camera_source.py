"""Hand tracking with a real camera. Frames are never stored, logged or sent."""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from typing import Any, Protocol

from app.schemas.tracking import (
    HandClick,
    HandPointer,
    TrackingError,
    TrackingStatus,
)
from app.tracking.camera import (
    CameraError,
    CameraStalledError,
    FrameGrabber,
    open_camera,
)
from app.tracking.config import CameraConfig
from app.tracking.detector import Hand, HandDetector
from app.tracking.pointer import HandPointerTracker
from app.tracking.source import Emit, ThreadedTrackingSource

logger = logging.getLogger(__name__)

STALL_SECONDS = 2.0
# Loading MediaPipe cannot be interrupted; stop() gives up on the thread after
# this long, and the thread then exits without ever opening the camera.
STOP_TIMEOUT_SECONDS = 2.5

# One camera at a time, also while an abandoned source is still letting go.
# One lock per camera, so that a camera that hangs does not block the others.
_DEVICE_LOCKS: defaultdict[int, threading.Lock] = defaultdict(threading.Lock)


class Detector(Protocol):
    def detect(self, frame: Any) -> tuple[Hand | None, float]: ...

    def close(self) -> None: ...


class Capture(Protocol):
    def read(self) -> tuple[bool, Any]: ...

    def release(self) -> None: ...


DetectorFactory = Callable[[CameraConfig], Detector]
# Gets the camera number and an event that is set when opening should be given up.
CaptureOpener = Callable[[int, threading.Event], Capture]


def load_detector(config: CameraConfig) -> Detector:
    # Imported here: the API and the tests must start without these packages.
    import cv2
    import mediapipe as mp

    return HandDetector(cv2, mp, config.model_path, config.confidence)


def open_capture(index: int, cancelled: threading.Event) -> Capture:
    import cv2

    capture, _frame, backend = open_camera(cv2, index, cancelled=cancelled)
    logger.info("Camera %d opened (%s)", index, backend)
    return capture


class CameraSource(ThreadedTrackingSource):
    def __init__(
        self,
        config: CameraConfig = CameraConfig(),
        *,
        detector_factory: DetectorFactory = load_detector,
        capture_opener: CaptureOpener = open_capture,
        clock: Callable[[], float] = time.monotonic,
        stall_seconds: float = STALL_SECONDS,
        stop_timeout: float = STOP_TIMEOUT_SECONDS,
    ) -> None:
        super().__init__(stop_timeout)
        self._config = config
        self._detector_factory = detector_factory
        self._capture_opener = capture_opener
        self._clock = clock
        self._stall_seconds = stall_seconds

    def run(self, camera: int, emit: Emit, stopping: threading.Event) -> None:
        def fail(error: TrackingError) -> None:
            if not stopping.is_set():
                emit(TrackingStatus(state="error", error=error, camera=camera))

        if not self._config.model_path.is_file():
            logger.error("Hand model not found: %s", self._config.model_path)
            fail("model_missing")
            return
        try:
            detector = self._detector_factory(self._config)
        except ImportError as error:
            logger.error(
                "MediaPipe or OpenCV is missing or broken (%s). Run: "
                "python -m pip install -r requirements.txt",
                error,
            )
            fail("tracking_failed")
            return
        except Exception:
            logger.exception("Could not load the hand detector")
            fail("tracking_failed")
            return

        # Errors are reported before the clean-up, which can take a moment.
        try:
            if not stopping.is_set():
                self._track(camera, detector, emit, stopping, fail)
        finally:
            detector.close()

    def _track(
        self,
        camera: int,
        detector: Detector,
        emit: Emit,
        stopping: threading.Event,
        fail: Callable[[TrackingError], None],
    ) -> None:
        grabber = FrameGrabber(
            lambda cancelled: self._capture_opener(camera, cancelled),
            stall_timeout=self._stall_seconds,
            device_lock=_DEVICE_LOCKS[camera],
        )
        try:
            self._process(camera, grabber, detector, emit, stopping)
        except CameraStalledError as error:
            logger.warning("Camera %d: %s", camera, error)
            fail("camera_lost")
        except CameraError as error:
            logger.warning("%s", error)
            fail("camera_unavailable")
        except Exception:
            logger.exception("Hand tracking failed")
            fail("tracking_failed")
        finally:
            grabber.close()

    def _process(
        self,
        camera: int,
        grabber: FrameGrabber,
        detector: Detector,
        emit: Emit,
        stopping: threading.Event,
    ) -> None:
        tracker = HandPointerTracker()
        interval = 1 / self._config.fps
        seen = 0
        active = False
        visible = False
        due = time.perf_counter()
        while not stopping.wait(max(due - time.perf_counter(), 0)):
            item = grabber.wait_newer(seen)
            if item is None:
                continue
            seen, frame = item
            # Never try to catch up on missed slots.
            due = max(due + interval, time.perf_counter())
            hand, _elapsed_ms = detector.detect(frame)
            image, world = hand if hand is not None else (None, None)
            output = tracker.update(self._clock(), image, world)
            if not active:
                emit(TrackingStatus(state="active", camera=camera))
                active = True
            # A hidden pointer is news only once.
            if output.visible or visible:
                emit(
                    HandPointer(
                        visible=output.visible,
                        x=output.x,
                        y=output.y,
                        pinched=output.pinched,
                    )
                )
            visible = output.visible
            if output.clicked is not None:
                emit(HandClick(x=output.clicked[0], y=output.clicked[1]))
