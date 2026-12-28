"""Runs a calibration inside a tracking source and keeps the values in use.

Used from the source's thread only; shared by the camera and the simulator.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime

from app.schemas.tracking import (
    CalibrationAction,
    CalibrationEnded,
    CalibrationEndReason,
    CalibrationInfo,
    CalibrationProgress,
    ServerMessage,
)
from app.tracking.calibration_session import (
    CalibrationEvent,
    CalibrationSession,
    CalibrationSessionFactory,
)
from app.tracking.calibration_store import CalibrationStore
from app.tracking.calibration_values import Calibration
from app.tracking.detector import Hand
from app.tracking.hands import Side

logger = logging.getLogger(__name__)

PROGRESS_INTERVAL = 1 / 15


class UnavailableSession:
    """Stands in while there is no calibration implementation."""

    candidate: Calibration | None = None

    def update(
        self, now: float, hands: Mapping[Side, Hand]
    ) -> list[CalibrationEvent]:
        return [CalibrationEnded(reason="failed")]

    def redo(self) -> list[CalibrationEvent]:
        return [CalibrationEnded(reason="failed")]


def load_session(base: Calibration, hands: int) -> CalibrationSession:
    try:
        from app.tracking.calibration import create_session
    except ModuleNotFoundError as error:
        if error.name != "app.tracking.calibration":
            raise
        logger.warning("Calibration is not implemented yet")
        return UnavailableSession()
    return create_session(base, hands)


class CalibrationRunner:
    def __init__(
        self,
        camera: int,
        hands: int,
        emit: Callable[[ServerMessage], None],
        store: CalibrationStore,
        factory: CalibrationSessionFactory = load_session,
    ) -> None:
        self._camera = camera
        self._hands = hands
        self._emit = emit
        self._store = store
        self._factory = factory
        try:
            stored = store.load(camera)
        except Exception:
            logger.exception("Could not load the calibration; using the defaults")
            stored = None
        self._stored = stored or Calibration()
        self._session: CalibrationSession | None = None
        self._clear()

    @property
    def values(self) -> Calibration:
        """What the pointers should use now."""
        return self._candidate or self._stored

    @property
    def measuring(self) -> bool:
        """True while no pointer or click may reach the page."""
        return self._session is not None and self._candidate is None

    def announce(self) -> None:
        """Tell the pages what is saved for this camera."""
        when = self._stored.calibrated_at
        self._emit(
            CalibrationInfo(
                calibrated_at=None if when is None else when.isoformat(),
                summary=None if when is None else self._stored.summary(),
            )
        )

    def command(self, action: CalibrationAction) -> None:
        if action == "start":
            self._drop()
            try:
                self._session = self._factory(self._stored, self._hands)
            except Exception:
                logger.exception("Could not start the calibration")
                self._end("failed")
        elif action == "cancel":
            self._drop()
        elif self._session is None:
            return
        elif action == "redo":
            if self._candidate is not None:
                self.announce()
            self._clear()
            try:
                events = self._session.redo()
            except Exception:
                logger.exception("Calibration failed")
                self._end("failed")
                return
            self._handle(events)
        elif self._candidate is not None:  # save
            saved = replace(
                self._candidate, calibrated_at=datetime.now().astimezone()
            )
            try:
                self._store.save(self._camera, saved)
            except Exception:
                logger.exception("Could not save the calibration")
                self._end("failed")
                return
            self._stored = saved
            self._session = None
            self._clear()
            self.announce()
            self._emit(CalibrationEnded(reason="saved"))

    def frame(self, now: float, hands: Mapping[Side, Hand]) -> None:
        if self._session is None:
            return
        try:
            events = self._session.update(now, hands)
            candidate = self._session.candidate
        except Exception:
            logger.exception("Calibration failed")
            self._end("failed")
            return
        if candidate != self._candidate:
            self._candidate = candidate
            if candidate is not None:
                # No date yet: that is how a page tells it from a saved one.
                self._emit(
                    CalibrationInfo(calibrated_at=None, summary=candidate.summary())
                )
        self._handle(events)
        self._flush(now)

    def _handle(self, events: list[CalibrationEvent]) -> None:
        for event in events:
            if isinstance(event, CalibrationProgress):
                self._pending = event
            else:
                self._end(event.reason)
                return

    def _flush(self, now: float) -> None:
        if self._pending is None or self._pending == self._sent:
            return
        if now - self._sent_at < PROGRESS_INTERVAL:
            return  # stays pending, so the last change is never lost
        self._sent, self._sent_at = self._pending, now
        self._emit(self._pending)

    def _clear(self) -> None:
        self._candidate: Calibration | None = None
        self._pending: CalibrationProgress | None = None
        self._sent: CalibrationProgress | None = None
        self._sent_at = float("-inf")

    def _drop(self) -> None:
        """Forget the run and go back to the saved values."""
        had_candidate = self._candidate is not None
        self._session = None
        self._clear()
        if had_candidate:
            self.announce()

    def _end(self, reason: CalibrationEndReason) -> None:
        self._drop()
        self._emit(CalibrationEnded(reason=reason))
