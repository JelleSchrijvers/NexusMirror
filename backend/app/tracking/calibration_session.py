"""What a calibration run looks like to the tracking source.

The implementation belongs in app/tracking/calibration.py, which must provide
`create_session(base: Calibration, hands: int) -> CalibrationSession`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Protocol

from app.schemas.tracking import CalibrationEnded, CalibrationProgress
from app.tracking.calibration_values import Calibration
from app.tracking.detector import Hand
from app.tracking.hands import Side

CalibrationEvent = CalibrationProgress | CalibrationEnded


class CalibrationSession(Protocol):
    """One calibration run, pure: no threads, clocks, files or MediaPipe.

    The source calls update() for every processed frame from one thread. Return the
    current CalibrationProgress whenever you like, also every frame: the source
    sends only changes, at most about 15 a second. Return
    CalibrationEnded(reason="timeout" or "failed") to give up; the session is
    dropped then. Saving and cancelling are the source's job.

    The keys of `hands` were assigned with base.swap_labels. Each Hand keeps
    MediaPipe's raw label, to check that setting against the hand positions.
    """

    @property
    def candidate(self) -> Calibration | None:
        """None while measuring. Set by the update() that starts the check step,
        with calibrated_at=None; the source then tracks with these values."""
        ...

    def update(
        self, now: float, hands: Mapping[Side, Hand]
    ) -> list[CalibrationEvent]:
        """`now` is in seconds from a monotonic clock; `hands` can be empty."""
        ...

    def redo(self) -> list[CalibrationEvent]:
        """Start again from the first step; candidate becomes None."""
        ...


# Gets the values now in use and the number of hands being tracked (1 or 2).
CalibrationSessionFactory = Callable[[Calibration, int], CalibrationSession]
