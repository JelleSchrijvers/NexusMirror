"""A fake hand, to build and test the cursor without a camera.

NEXUSMIRROR_TRACKING_SOURCE=simulator
"""

import math
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass

from app.schemas.tracking import HandClick, HandPointer, TrackingStatus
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


class SimulatorSource(ThreadedTrackingSource):
    def __init__(
        self,
        steps: Sequence[SimStep] | None = None,
        interval: float = 1 / RATE_HZ,
        repeat: bool = True,
    ) -> None:
        super().__init__()
        self._steps = tuple(default_script() if steps is None else steps)
        if not self._steps:
            raise ValueError("The simulator needs at least one step")
        self._interval = interval
        self._repeat = repeat

    def run(self, camera: int, emit: Emit, stopping: threading.Event) -> None:
        emit(TrackingStatus(state="active", camera=camera))
        was_pinched = False
        due = time.monotonic()
        index = 0
        while not stopping.is_set():
            if index < len(self._steps):
                step = self._steps[index]
                index = (index + 1) % len(self._steps) if self._repeat else index + 1
                pinched = step.visible and step.pinched
                emit(
                    HandPointer(
                        visible=step.visible, x=step.x, y=step.y, pinched=pinched
                    )
                )
                if pinched and not was_pinched:
                    emit(HandClick(x=step.x, y=step.y))
                was_pinched = pinched
            # A finished script keeps the thread alive, as a camera would.
            due = max(due + self._interval, time.monotonic())
            stopping.wait(due - time.monotonic())
