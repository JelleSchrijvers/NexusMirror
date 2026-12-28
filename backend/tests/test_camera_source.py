import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.schemas.tracking import HandClick, HandPointer, ServerMessage, TrackingStatus
from app.tracking import camera_source
from app.tracking.camera import CameraOpenError, open_camera
from app.tracking.camera_source import CameraSource
from app.tracking.config import CameraConfig
from app.tracking.detector import Hand

BACKEND_DIR = Path(__file__).resolve().parents[1]


def make_hand(pinched: bool, x: float = 0.5, label: str = "Left") -> Hand:
    image = [(x, 0.45)] * 21
    world = [(0.0, 0.0, 0.0)] * 21
    world[9] = (0.0, 0.1, 0.0)  # hand size 0.1
    world[8] = (0.0, 0.1 if pinched else 0.2, 0.0)
    world[4] = (0.0, 0.1, 0.0) if pinched else (0.0, 0.05, 0.0)
    return Hand(image, world, label, 0.9)


class FakeCapture:
    def __init__(self, frames: int | None = None, fail: bool = False) -> None:
        self.frames = frames  # None: never stops
        self.fail = fail
        self.released = threading.Event()

    def read(self) -> tuple[bool, Any]:
        time.sleep(0.005)
        if self.fail:
            raise OSError("driver broke")
        if self.frames is not None:
            if self.frames == 0:
                return False, None
            self.frames -= 1
        return True, object()

    def release(self) -> None:
        self.released.set()


class FakeDetector:
    # Each script entry: no hand, one hand, or a list of hands.
    def __init__(
        self, script: list[Hand | list[Hand] | None], error: bool = False
    ) -> None:
        self.script = script
        self.error = error
        self.calls = 0
        self.closed = threading.Event()

    def detect(self, frame: Any) -> tuple[list[Hand], float]:
        if self.error:
            raise RuntimeError("detector broke")
        entry = self.script[min(self.calls, len(self.script) - 1)] if self.script else None
        self.calls += 1
        if isinstance(entry, Hand):
            return [entry], 1.0
        return entry or [], 1.0

    def close(self) -> None:
        self.closed.set()


class Run:
    """A CameraSource with fakes, collecting what it emits."""

    def __init__(
        self,
        tmp_path: Path,
        detector: FakeDetector | None = None,
        opener: Callable[[int, threading.Event], Any] | None = None,
        capture: FakeCapture | None = None,
        **options: Any,
    ) -> None:
        model = tmp_path / "model.task"
        model.write_bytes(b"model")
        self.detector = detector or FakeDetector([])
        self.capture = capture or FakeCapture()
        self.messages: list[ServerMessage] = []
        ticks = iter(range(10_000))
        options.setdefault("detector_factory", lambda _config, _hands: self.detector)
        hands = options.pop("hands", 2)
        self.source = CameraSource(
            CameraConfig(model_path=model, fps=30),
            capture_opener=opener or (lambda _index, _cancelled: self.capture),
            # 0.1 s per frame for the tracker, however fast the test runs.
            clock=lambda: next(ticks) / 10,
            **options,
        )
        self.source.start(0, hands, self.messages.append)

    def wait(self, condition: Callable[[], bool]) -> None:
        deadline = time.monotonic() + 5
        while not condition():
            assert time.monotonic() < deadline, self.messages
            time.sleep(0.01)

    def statuses(self) -> list[tuple[str, str | None]]:
        return [
            (m.state, m.error) for m in self.messages if isinstance(m, TrackingStatus)
        ]

    def assert_cleaned_up(self) -> None:
        assert self.capture.released.wait(2)
        assert self.detector.closed.wait(2)
        assert camera_source._DEVICE_LOCKS[0].acquire(timeout=2)
        camera_source._DEVICE_LOCKS[0].release()


def test_active_only_after_the_first_frame_then_stop_releases(tmp_path: Path) -> None:
    run = Run(tmp_path)
    run.wait(lambda: run.statuses() == [("active", None)])
    assert run.detector.calls >= 1
    run.source.stop()
    run.assert_cleaned_up()
    assert run.statuses() == [("active", None)]


def test_one_click_for_a_scripted_pinch_and_invisible_once(tmp_path: Path) -> None:
    opened, pinched = make_hand(False), make_hand(True)
    script = [None] * 3 + [opened] * 5 + [pinched] * 5 + [opened] * 3 + [None]
    run = Run(tmp_path, detector=FakeDetector(script))
    run.wait(lambda: run.detector.calls > len(script) + 10)
    run.source.stop()
    pointers = [m for m in run.messages if isinstance(m, HandPointer)]
    assert len([m for m in run.messages if isinstance(m, HandClick)]) == 1
    assert [m.visible for m in pointers].count(False) == 1
    assert pointers[0].visible and not pointers[-1].visible
    assert any(m.pinched for m in pointers)


def test_two_hands_pinch_and_click_independently(tmp_path: Path) -> None:
    def frame(left: bool, right: bool) -> list[Hand]:
        # Camera left is the user's right hand; MediaPipe's labels are swapped.
        return [
            make_hand(right, x=0.3, label="Left"),
            make_hand(left, x=0.7, label="Right"),
        ]

    script = [frame(False, False)] * 5 + [frame(True, False)] * 3
    script += [frame(True, True)] * 3 + [frame(False, True)] * 3
    script += [frame(False, False)]
    script = [hands[::-1] if i % 2 else hands for i, hands in enumerate(script)]
    run = Run(tmp_path, detector=FakeDetector(script))
    run.wait(lambda: run.detector.calls > len(script) + 3)
    run.source.stop()
    clicks = [m for m in run.messages if isinstance(m, HandClick)]
    assert [click.hand for click in clicks] == ["left", "right"]
    # Mirrored: the user's left hand is on the left of the screen.
    assert clicks[0].x < 0.5 < clicks[1].x
    for side, pinched_x in (("left", clicks[0].x), ("right", clicks[1].x)):
        mine = [m for m in run.messages if isinstance(m, HandPointer) and m.hand == side]
        assert all(m.x == pytest.approx(pinched_x) for m in mine if m.visible)
        assert any(m.pinched for m in mine) and not mine[-1].pinched


def test_one_hand_mode_keeps_the_real_side(tmp_path: Path) -> None:
    hand = make_hand(False, x=0.7, label="Right")
    run = Run(tmp_path, detector=FakeDetector([hand]), hands=1)
    run.wait(lambda: run.detector.calls > 8)
    run.source.stop()
    assert {m.hand for m in run.messages if isinstance(m, HandPointer)} == {"left"}


def test_frame_rate_is_limited(tmp_path: Path) -> None:
    run = Run(tmp_path)
    run.wait(lambda: run.detector.calls > 0)
    time.sleep(0.5)
    run.source.stop()
    assert run.detector.calls <= 19  # 30 fps in this test, frames at 200 fps


def test_missing_model(tmp_path: Path) -> None:
    messages: list[ServerMessage] = []
    source = CameraSource(CameraConfig(model_path=tmp_path / "none.task"))
    source.run(0, 2, messages.append, threading.Event())
    assert [m.error for m in messages if isinstance(m, TrackingStatus)] == [
        "model_missing"
    ]


@pytest.mark.parametrize("error", [ImportError("no mediapipe"), ValueError("bad")])
def test_detector_that_cannot_load(
    tmp_path: Path, error: Exception, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(_config: CameraConfig, _hands: int) -> FakeDetector:
        raise error

    run = Run(tmp_path, detector_factory=broken)
    run.wait(lambda: run.statuses() == [("error", "tracking_failed")])
    run.source.stop()
    if isinstance(error, ImportError):
        assert "pip install" in caplog.text


def test_camera_that_cannot_be_opened(tmp_path: Path) -> None:
    def opener(index: int, _cancelled: threading.Event) -> FakeCapture:
        raise CameraOpenError(index, "cannot be opened")

    run = Run(tmp_path, opener=opener)
    run.wait(lambda: run.statuses() == [("error", "camera_unavailable")])
    assert run.detector.closed.wait(2)
    run.source.stop()


def test_camera_that_stops_giving_frames(tmp_path: Path) -> None:
    run = Run(tmp_path, capture=FakeCapture(frames=20), stall_seconds=0.2)
    run.wait(lambda: ("error", "camera_lost") in run.statuses())
    run.assert_cleaned_up()
    assert run.statuses() == [("active", None), ("error", "camera_lost")]
    run.source.stop()


@pytest.mark.parametrize("where", ["camera", "detector"])
def test_unexpected_errors(tmp_path: Path, where: str) -> None:
    run = Run(
        tmp_path,
        capture=FakeCapture(fail=where == "camera"),
        detector=FakeDetector([], error=where == "detector"),
    )
    run.wait(lambda: run.statuses() == [("error", "tracking_failed")])
    run.assert_cleaned_up()
    run.source.stop()


def test_stop_while_the_camera_is_opening(tmp_path: Path) -> None:
    opening, finish = threading.Event(), threading.Event()
    capture = FakeCapture()

    def slow(_index: int, _cancelled: threading.Event) -> FakeCapture:
        opening.set()
        finish.wait(10)  # like cv2.VideoCapture(), which cannot be interrupted
        return capture

    run = Run(tmp_path, opener=slow, capture=capture)
    assert opening.wait(2)
    started = time.monotonic()
    run.source.stop()
    assert time.monotonic() - started < 2
    assert run.detector.closed.is_set()
    finish.set()
    run.assert_cleaned_up()  # released as soon as opening returns
    assert run.statuses() == []


def test_stop_while_the_detector_is_loading_never_opens_the_camera(
    tmp_path: Path,
) -> None:
    loading, finish = threading.Event(), threading.Event()
    detector = FakeDetector([])
    opened: list[int] = []

    def slow(_config: CameraConfig, _hands: int) -> FakeDetector:
        loading.set()
        finish.wait(10)
        return detector

    run = Run(
        tmp_path,
        detector=detector,
        detector_factory=slow,
        opener=lambda index, _c: opened.append(index),
        stop_timeout=0.1,
    )
    assert loading.wait(2)
    run.source.stop()
    finish.set()
    assert detector.closed.wait(2)
    assert opened == [] and run.messages == []


class FakeCv2:
    CAP_ANY = 0
    CAP_DSHOW = 700
    CAP_PROP_FRAME_WIDTH = 3
    CAP_PROP_FRAME_HEIGHT = 4

    def __init__(self) -> None:
        self.capture = FakeCapture(frames=0)
        self.capture.isOpened = lambda: True  # type: ignore[attr-defined]
        self.capture.set = lambda *_: True  # type: ignore[attr-defined]

    def VideoCapture(self, _index: int, _backend: int) -> FakeCapture:
        return self.capture


def test_cancelled_opening_releases_without_waiting_for_a_frame() -> None:
    cv2 = FakeCv2()
    cancelled = threading.Event()
    threading.Timer(0.1, cancelled.set).start()
    started = time.monotonic()
    with pytest.raises(CameraOpenError):
        open_camera(cv2, 0, cancelled=cancelled)
    assert time.monotonic() - started < 2
    assert cv2.capture.released.is_set()


def test_config_from_env() -> None:
    assert CameraConfig.from_env({}) == CameraConfig()
    assert (CameraConfig().fps, CameraConfig().confidence) == (15, 0.7)
    config = CameraConfig.from_env(
        {
            "NEXUSMIRROR_MODEL_PATH": "x.task",
            "NEXUSMIRROR_TRACKING_FPS": "10",
            "NEXUSMIRROR_DETECTION_CONFIDENCE": "0.5",
        }
    )
    assert config == CameraConfig(Path("x.task"), 10, 0.5)


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("NEXUSMIRROR_TRACKING_FPS", "0"),
        ("NEXUSMIRROR_TRACKING_FPS", "nan"),
        ("NEXUSMIRROR_TRACKING_FPS", "fast"),
        ("NEXUSMIRROR_DETECTION_CONFIDENCE", "1.5"),
    ],
)
def test_config_rejects_bad_values(variable: str, value: str) -> None:
    with pytest.raises(ValueError, match=variable):
        CameraConfig.from_env({variable: value})


def test_importing_the_app_loads_neither_mediapipe_nor_opencv() -> None:
    code = (
        "import sys, app.main; "
        "print([m for m in ('mediapipe', 'cv2', 'numpy') if m in sys.modules])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "NEXUSMIRROR_TRACKING_SOURCE": "camera"},
    )
    assert result.stdout.strip() == "[]"
