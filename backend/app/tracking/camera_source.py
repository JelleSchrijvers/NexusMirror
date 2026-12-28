"""Hand tracking with a real camera. Frames are never stored, logged or sent."""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from typing import Any, Protocol

from app.schemas.tracking import (
    CalibrationAction,
    HandClick,
    HandPointer,
    TrackingError,
    TrackingStatus,
)
from app.tracking.calibration_runner import CalibrationRunner, load_session
from app.tracking.calibration_session import CalibrationSessionFactory
from app.tracking.calibration_store import CalibrationStore, MemoryCalibrationStore
from app.tracking.calibration_values import Calibration
from app.tracking.camera import (
    CameraError,
    CameraStalledError,
    FrameGrabber,
    open_camera,
)
from app.tracking.config import CameraConfig
from app.tracking.detector import Hand, HandDetector
from app.tracking.hands import SIDES, HandAssigner, Side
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
    def detect(self, frame: Any) -> tuple[list[Hand], float]: ...

    def close(self) -> None: ...


class Capture(Protocol):
    def read(self) -> tuple[bool, Any]: ...

    def release(self) -> None: ...


# Gets the settings and the number of hands to look for.
DetectorFactory = Callable[[CameraConfig, int], Detector]
# Gets the camera number and an event that is set when opening should be given up.
CaptureOpener = Callable[[int, threading.Event], Capture]


def load_detector(config: CameraConfig, hands: int) -> Detector:
    # Imported here: the API and the tests must start without these packages.
    import cv2
    import mediapipe as mp

    return HandDetector(cv2, mp, config.model_path, config.confidence, hands)


def open_capture(index: int, cancelled: threading.Event) -> Capture:
    import cv2

    capture, _frame, backend = open_camera(cv2, index, cancelled=cancelled)
    logger.info("Camera %d opened (%s)", index, backend)
    return capture


class _Pointers:
    """One tracker per side, built for one set of calibration values."""

    def __init__(self, values: Calibration, measuring: bool, emit: Emit) -> None:
        self.key = _pointer_key(values, measuring)
        self._measuring = measuring
        self._emit = emit
        self._assigner = HandAssigner(values.swap_labels)
        self._trackers = {
            side: HandPointerTracker(values.pointer_config(side)) for side in SIDES
        }
        self._visible: set[Side] = set()

    def assign(self, now: float, hands: list[Hand]) -> dict[Side, Hand]:
        return self._assigner.assign(now, hands)

    def update(self, now: float, hands: dict[Side, Hand]) -> None:
        # While measuring, a pointer or click would act on the page.
        if self._measuring:
            return
        for side, tracker in self._trackers.items():
            hand = hands.get(side)
            image, world = (None, None) if hand is None else (hand.image, hand.world)
            output = tracker.update(now, image, world)
            # A hidden pointer is news only once.
            if output.visible or side in self._visible:
                self._emit(
                    HandPointer(
                        hand=side,
                        visible=output.visible,
                        x=output.x,
                        y=output.y,
                        pinched=output.pinched,
                    )
                )
            if output.visible:
                self._visible.add(side)
            else:
                self._visible.discard(side)
            if output.clicked is not None:
                x, y = output.clicked
                self._emit(HandClick(hand=side, x=x, y=y))

    def hide(self) -> None:
        for side in SIDES:
            if side in self._visible:
                self._emit(
                    HandPointer(hand=side, visible=False, x=0, y=0, pinched=False)
                )
        self._visible.clear()


def _pointer_key(values: Calibration, measuring: bool) -> tuple[Calibration, bool]:
    # Saving only adds the date; that must not reset the pointers.
    return replace(values, calibrated_at=None), measuring


class CameraSource(ThreadedTrackingSource):
    calibrates = True

    def __init__(
        self,
        config: CameraConfig = CameraConfig(),
        *,
        detector_factory: DetectorFactory = load_detector,
        capture_opener: CaptureOpener = open_capture,
        clock: Callable[[], float] = time.monotonic,
        stall_seconds: float = STALL_SECONDS,
        stop_timeout: float = STOP_TIMEOUT_SECONDS,
        calibration_store: CalibrationStore | None = None,
        session_factory: CalibrationSessionFactory = load_session,
    ) -> None:
        super().__init__(stop_timeout)
        self._config = config
        self._detector_factory = detector_factory
        self._capture_opener = capture_opener
        self._clock = clock
        self._stall_seconds = stall_seconds
        self._store = calibration_store or MemoryCalibrationStore()
        self._session_factory = session_factory

    def run(
        self, camera: int, hands: int, emit: Emit, stopping: threading.Event
    ) -> None:
        def fail(error: TrackingError) -> None:
            if not stopping.is_set():
                emit(TrackingStatus(state="error", error=error, camera=camera))

        if not self._config.model_path.is_file():
            logger.error("Hand model not found: %s", self._config.model_path)
            fail("model_missing")
            return
        try:
            detector = self._detector_factory(self._config, hands)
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
                self._track(camera, hands, detector, emit, stopping, fail)
        finally:
            detector.close()

    def _track(
        self,
        camera: int,
        hands: int,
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
            self._process(camera, hands, grabber, detector, emit, stopping)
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
        hands: int,
        grabber: FrameGrabber,
        detector: Detector,
        emit: Emit,
        stopping: threading.Event,
    ) -> None:
        calibration = CalibrationRunner(
            camera, hands, emit, self._store, self._session_factory
        )
        pointers = _Pointers(calibration.values, calibration.measuring, emit)

        def follow_calibration() -> bool:
            nonlocal pointers
            if pointers.key == _pointer_key(calibration.values, calibration.measuring):
                return False
            pointers.hide()
            pointers = _Pointers(calibration.values, calibration.measuring, emit)
            return True

        interval = 1 / self._config.fps
        seen = 0
        active = False
        due = time.perf_counter()
        while not stopping.wait(max(due - time.perf_counter(), 0)):
            item = grabber.wait_newer(seen)
            if item is None:
                continue
            seen, frame = item
            # Never try to catch up on missed slots.
            due = max(due + interval, time.perf_counter())
            found, _elapsed_ms = detector.detect(frame)
            if not active:
                emit(TrackingStatus(state="active", camera=camera))
                calibration.announce()
                active = True
            for action in self.take_commands():
                calibration.command(action)
            follow_calibration()
            now = self._clock()
            assigned = pointers.assign(now, found)
            calibration.frame(now, assigned)
            if follow_calibration():
                # The new values may map MediaPipe's labels the other way round.
                assigned = pointers.assign(now, found)
            pointers.update(now, assigned)
