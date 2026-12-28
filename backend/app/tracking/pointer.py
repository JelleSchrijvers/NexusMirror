"""Turn MediaPipe hand landmarks into a steady pointer and single clicks.

Plain maths on tuples: no MediaPipe, OpenCV or numpy, so it runs and is tested
on any machine. Landmark numbers follow MediaPipe's 21-point hand model.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, replace

WRIST, THUMB_TIP, INDEX_KNUCKLE, INDEX_TIP, MIDDLE_KNUCKLE = 0, 4, 5, 8, 9
LANDMARK_COUNT = 21

Point = tuple[float, float]
Point3D = tuple[float, float, float]


@dataclass(frozen=True)
class PointerConfig:
    pinch_enter: float = 0.70
    pinch_release: float = 0.85
    zone_left: float = 0.20
    zone_right: float = 0.80
    zone_top: float = 0.15
    zone_bottom: float = 0.70
    appear_seconds: float = 0.2
    lost_seconds: float = 0.4
    blink_seconds: float = 0.25
    click_lookback_seconds: float = 0.12
    min_cutoff: float = 1.2
    beta: float = 4.0

    def __post_init__(self) -> None:
        if not 0 < self.pinch_enter < self.pinch_release:
            raise ValueError("pinch_enter must be above 0 and below pinch_release")
        if not 0 <= self.zone_left < self.zone_right <= 1:
            raise ValueError("zone_left must be below zone_right, both within 0..1")
        if not 0 <= self.zone_top < self.zone_bottom <= 1:
            raise ValueError("zone_top must be below zone_bottom, both within 0..1")
        if min(
            self.appear_seconds,
            self.lost_seconds,
            self.blink_seconds,
            self.click_lookback_seconds,
        ) < 0:
            raise ValueError("time settings cannot be negative")
        if self.min_cutoff <= 0 or self.beta < 0:
            raise ValueError("min_cutoff must be above 0 and beta cannot be negative")


@dataclass(frozen=True)
class PointerOutput:
    visible: bool
    x: float
    y: float
    pinched: bool
    clicked: tuple[float, float] | None


_HIDDEN = PointerOutput(visible=False, x=0.0, y=0.0, pinched=False, clicked=None)


def pinch_ratio(world: Sequence[Point3D]) -> float | None:
    """Thumb-to-index distance over hand size, in MediaPipe's metric 3D points.

    The flat image would make a hand pointing at the camera look shorter and
    inflate the ratio even when the fingers touch, so the 3D points are used.
    """
    hand_size = math.dist(world[WRIST], world[MIDDLE_KNUCKLE])
    if hand_size == 0:
        return None
    return math.dist(world[THUMB_TIP], world[INDEX_TIP]) / hand_size


def to_screen(x: float, y: float, config: PointerConfig) -> Point:
    """Camera fractions to screen fractions: mirrored in x, zone stretched to the screen."""
    # Mirror first so the user's hand moves the way they expect in a mirror; the
    # zone is then applied to the mirrored image, which keeps it symmetric.
    mirrored_x = 1.0 - x
    screen_x = (mirrored_x - config.zone_left) / (config.zone_right - config.zone_left)
    screen_y = (y - config.zone_top) / (config.zone_bottom - config.zone_top)
    return _clamp01(screen_x), _clamp01(screen_y)


def _clamp01(value: float) -> float:
    return min(1.0, max(0.0, value))


class OneEuroFilter:
    """Smooths one value: heavy smoothing at rest, light smoothing when moving fast."""

    def __init__(self, min_cutoff: float, beta: float, d_cutoff: float = 1.0) -> None:
        self._min_cutoff = min_cutoff
        self._beta = beta
        self._d_cutoff = d_cutoff
        self._value: float | None = None
        self._derivative = 0.0
        self._time: float | None = None

    def filter(self, value: float, t: float) -> float:
        if self._value is None or self._time is None:
            self._value = value
            self._time = t
            return value
        dt = t - self._time
        # A repeated or out-of-order timestamp would divide by zero; keep the last value.
        if dt <= 0:
            return self._value
        raw_derivative = (value - self._value) / dt
        self._derivative = _lowpass(
            raw_derivative, self._derivative, _alpha(self._d_cutoff, dt)
        )
        cutoff = self._min_cutoff + self._beta * abs(self._derivative)
        self._value = _lowpass(value, self._value, _alpha(cutoff, dt))
        self._time = t
        return self._value

    def reset(self) -> None:
        self._value = None
        self._derivative = 0.0
        self._time = None


def _alpha(cutoff: float, dt: float) -> float:
    tau = 1.0 / (2.0 * math.pi * cutoff)
    return 1.0 / (1.0 + tau / dt)


def _lowpass(value: float, previous: float, alpha: float) -> float:
    return alpha * value + (1.0 - alpha) * previous


class HandPointerTracker:
    """Pointer position and pinch clicks from one hand, frame by frame.

    Feed each camera frame with update(); pass None for both landmark lists
    when no hand was found.
    """

    def __init__(self, config: PointerConfig = PointerConfig()) -> None:
        self._config = config
        self._now: float | None = None
        self._output = _HIDDEN
        self._reset_session()

    def reset(self) -> None:
        self._now = None
        self._output = _HIDDEN
        self._reset_session()

    def update(
        self,
        now: float,
        image: Sequence[Point] | None,
        world: Sequence[Point3D] | None,
    ) -> PointerOutput:
        # Equal or earlier timestamps would give a zero or negative time step:
        # repeat the last answer and change nothing.
        if self._now is not None and now <= self._now:
            return replace(self._output, clicked=None)
        measured = self._measure(image, world)
        if (
            self._last_seen is not None
            and now - self._last_seen > self._config.lost_seconds
        ):
            self._reset_session()
        previous = self._now
        self._now = now
        if measured is None:
            self._output = self._without_hand()
        else:
            ratio, raw = measured
            self._output = self._with_hand(now, previous, ratio, raw)
        return self._output

    def _measure(
        self,
        image: Sequence[Point] | None,
        world: Sequence[Point3D] | None,
    ) -> tuple[float, Point] | None:
        if image is None or world is None:
            return None
        if len(image) != LANDMARK_COUNT or len(world) != LANDMARK_COUNT:
            raise ValueError(
                f"expected {LANDMARK_COUNT} landmarks, got {len(image)} image "
                f"and {len(world)} world points"
            )
        if not all(math.isfinite(v) for point in (*image, *world) for v in point):
            return None
        ratio = pinch_ratio(world)
        if ratio is None:
            return None
        # Pointer is the index knuckle: it moves least while the thumb and index
        # close, so the click does not drag the cursor.
        return ratio, to_screen(*image[INDEX_KNUCKLE], self._config)

    def _with_hand(
        self, now: float, previous: float | None, ratio: float, raw: Point
    ) -> PointerOutput:
        config = self._config
        away = 0.0 if self._last_seen is None else now - self._last_seen
        if self._session_start is None:
            self._session_start = now
        self._last_seen = now
        if ratio > config.pinch_release:
            self._armed = True
        if not self._visible and now - self._session_start >= config.appear_seconds:
            self._visible = True

        if self._pinched:
            if ratio <= config.pinch_release:
                return self._visible_output()
            self._release(previous)

        smoothed = self._smooth(raw, now)
        if not self._visible:
            return _HIDDEN
        # A hand that comes back with closed fingers must open first: they may have
        # closed out of view. One or two missed frames do not count, because the
        # quick movement of a real pinch often makes the detector miss a frame.
        if away > config.blink_seconds and ratio <= config.pinch_release:
            self._armed = False
        if ratio < config.pinch_enter and self._armed:
            click = self._click_position(now, smoothed)
            self._pinched = True
            self._pos = click
            return PointerOutput(True, click[0], click[1], True, click)
        self._pos = smoothed
        self._record(now, smoothed)
        return PointerOutput(True, smoothed[0], smoothed[1], False, None)

    def _without_hand(self) -> PointerOutput:
        if not self._visible:
            # Appearing again must start from scratch, so a flicker never shows a cursor.
            self._reset_session()
            return _HIDDEN
        # Short gap: keep the last position and the pinch state.
        return self._visible_output()

    def _visible_output(self) -> PointerOutput:
        x, y = self._pos
        return PointerOutput(True, x, y, self._pinched, None)

    def _smooth(self, raw: Point, now: float) -> Point:
        return self._fx.filter(raw[0], now), self._fy.filter(raw[1], now)

    def _release(self, previous: float | None) -> None:
        # The filter was frozen during the pinch, so it would still hold the
        # pre-pinch position. Seeding it with the frozen point keeps the first
        # move after release a normal smoothed step instead of a jump.
        self._pinched = False
        self._fx.reset()
        self._fy.reset()
        if previous is not None:
            self._fx.filter(self._pos[0], previous)
            self._fy.filter(self._pos[1], previous)

    def _click_position(self, now: float, fallback: Point) -> Point:
        # The thumb and index close in a moment, pulling the hand with them; the
        # click belongs to where the pointer was just before the fingers moved.
        target = now - self._config.click_lookback_seconds
        chosen: Point | None = None
        for t, x, y in self._history:
            if t > target:
                break
            chosen = (x, y)
        if chosen is None and self._history:
            _, x, y = self._history[0]
            chosen = (x, y)
        return chosen if chosen is not None else fallback

    def _record(self, now: float, position: Point) -> None:
        self._history.append((now, position[0], position[1]))
        # Keep one entry at or before the lookback point; older ones can never
        # be the click position again.
        cutoff = now - self._config.click_lookback_seconds
        while len(self._history) >= 2 and self._history[1][0] <= cutoff:
            self._history.popleft()

    def _reset_session(self) -> None:
        config = self._config
        self._fx = OneEuroFilter(config.min_cutoff, config.beta)
        self._fy = OneEuroFilter(config.min_cutoff, config.beta)
        self._history: deque[tuple[float, float, float]] = deque()
        self._session_start: float | None = None
        self._last_seen: float | None = None
        self._visible = False
        self._armed = False
        self._pinched = False
        self._pos: Point = (0.0, 0.0)
