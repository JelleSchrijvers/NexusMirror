"""Fake hands and a fake calibration, to build and test without a camera.

NEXUSMIRROR_TRACKING_SOURCE=simulator
"""

import math
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from app.schemas.tracking import (
    CalibrationProgress,
    HandClick,
    HandPointer,
    ScreenPoint,
    TrackingStatus,
)
from app.tracking.calibration_runner import CalibrationRunner
from app.tracking.calibration_session import CalibrationEvent
from app.tracking.calibration_store import CalibrationStore, MemoryCalibrationStore
from app.tracking.calibration_values import Calibration
from app.tracking.detector import Hand
from app.tracking.hands import SIDES, Side
from app.tracking.source import Emit, ThreadedTrackingSource

RATE_HZ = 15
PINCH_STEPS = 4


@dataclass(frozen=True)
class SimStep:
    x: float
    y: float
    visible: bool = True
    pinched: bool = False


def _glide(
    start: tuple[float, float], end: tuple[float, float], steps: int
) -> list[SimStep]:
    result = []
    for number in range(1, steps + 1):
        progress = (1 - math.cos(math.pi * number / steps)) / 2  # ease in and out
        x, y = (a + (b - a) * progress for a, b in zip(start, end))
        result.append(SimStep(x, y))
    return result


def default_script() -> list[SimStep]:
    """One loop of about 15 s: three moves with a pinch each, then the hand leaves."""
    stops = [(0.2, 0.3), (0.8, 0.35), (0.5, 0.8), (0.2, 0.3)]
    script: list[SimStep] = []
    for start, end in zip(stops, stops[1:]):
        script += _glide(start, end, 3 * RATE_HZ)
        script += [SimStep(*end)] * (RATE_HZ // 2)
        script += [SimStep(*end, pinched=True)] * PINCH_STEPS
        script += [SimStep(*end)] * (RATE_HZ // 2)
    script += [SimStep(*stops[-1], visible=False)] * (2 * RATE_HZ)
    return script


def default_scripts() -> dict[Side, list[SimStep]]:
    """The right hand runs default_script(); the left one mirrors it half a loop later."""
    right = default_script()
    half = len(right) // 2
    left = [replace(step, x=1 - step.x) for step in right[half:] + right[:half]]
    return {"left": left, "right": right}


REACH_DOTS = ((0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9))
PINCHES = 3


class SimulatedCalibrationSession:
    """A calibration that walks through its steps on time alone."""

    def __init__(self, base: Calibration, hands: int, item_seconds: float = 1.0) -> None:
        self._base = base
        self._sides: tuple[Side, ...] = SIDES if hands == 2 else ("right",)
        self._item_seconds = item_seconds
        self.redo()

    def redo(self) -> list[CalibrationEvent]:
        self.candidate: Calibration | None = None
        self._started: float | None = None
        # (step, hand, index, total, target, hint) for each item of item_seconds
        self._items = [("hands", None, 0, 1, None, "show_hands")]
        self._items += [
            ("reach", None, i, len(REACH_DOTS), dot, "hold_still")
            for i, dot in enumerate(REACH_DOTS)
        ]
        self._items += [
            ("pinch", side, i, PINCHES, None, "open_hand" if i == 0 else None)
            for side in self._sides
            for i in range(PINCHES)
        ]
        return []

    def update(
        self, now: float, hands: Mapping[Side, Hand]
    ) -> list[CalibrationEvent]:
        if self._started is None:
            self._started = now
        position = (now - self._started) / self._item_seconds
        number = int(position)
        if number < len(self._items):
            step, side, index, total, target, hint = self._items[number]
            progress = round(position - number, 2)
        else:
            if self.candidate is None:
                self.candidate = replace(
                    self._base,
                    left_quality="clear" if "left" in self._sides else None,
                    right_quality="clear",
                )
            step, side, index, total, target, hint = "check", None, 0, 0, None, None
            progress = 0
        return [
            CalibrationProgress(
                step=step,
                hand=side,
                index=index,
                total=total,
                progress=progress,
                target=None if target is None else ScreenPoint(x=target[0], y=target[1]),
                hint=hint,
                left_seen="left" in self._sides,
                right_seen=True,
            )
        ]


class SimulatorSource(ThreadedTrackingSource):
    calibrates = True

    def __init__(
        self,
        steps: Mapping[Side, Sequence[SimStep]] | None = None,
        interval: float = 1 / RATE_HZ,
        repeat: bool = True,
        calibration_store: CalibrationStore | None = None,
        calibration_item_seconds: float = 1.0,
    ) -> None:
        super().__init__()
        scripts = default_scripts() if steps is None else steps
        self._steps = {side: tuple(script) for side, script in scripts.items()}
        if not self._steps or not all(self._steps.values()):
            raise ValueError("The simulator needs at least one step")
        self._interval = interval
        self._repeat = repeat
        self._store = calibration_store or MemoryCalibrationStore()
        self._item_seconds = calibration_item_seconds

    def run(
        self, camera: int, hands: int, emit: Emit, stopping: threading.Event
    ) -> None:
        calibration = CalibrationRunner(
            camera,
            hands,
            emit,
            self._store,
            lambda base, count: SimulatedCalibrationSession(
                base, count, self._item_seconds
            ),
        )
        # One hand keeps its real side: the right one if the script has it.
        sides = [side for side in SIDES if side in self._steps]
        if hands == 1:
            sides = sides[-1:]
        emit(TrackingStatus(state="active", camera=camera))
        calibration.announce()
        pinched: set[Side] = set()
        visible: set[Side] = set()
        due = time.monotonic()
        tick = 0
        while not stopping.is_set():
            for action in self.take_commands():
                calibration.command(action)
            calibration.frame(time.monotonic(), {})
            if calibration.measuring:
                for side in sides:
                    if side in visible:
                        emit(
                            HandPointer(
                                hand=side, visible=False, x=0, y=0, pinched=False
                            )
                        )
                visible.clear()
                pinched.clear()
            else:
                for side in sides:
                    script = self._steps[side]
                    if not self._repeat and tick >= len(script):
                        continue
                    step = script[tick % len(script)]
                    down = step.visible and step.pinched
                    emit(
                        HandPointer(
                            hand=side,
                            visible=step.visible,
                            x=step.x,
                            y=step.y,
                            pinched=down,
                        )
                    )
                    if down and side not in pinched:
                        emit(HandClick(hand=side, x=step.x, y=step.y))
                    pinched.add(side) if down else pinched.discard(side)
                    visible.add(side) if step.visible else visible.discard(side)
                tick += 1
            # A finished script keeps the thread alive, as a camera would.
            due = max(due + self._interval, time.monotonic())
            stopping.wait(due - time.monotonic())
