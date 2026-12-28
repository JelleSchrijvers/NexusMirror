"""Measures the user's hands and turns the measurements into calibration values.

Pure, like calibration_session.py: no clock, thread, file or MediaPipe. The caller
passes `now`, so a whole run can be replayed in a test.

Steps, in order: hands (open and still), reach (four dots), pinch (five per hand),
check (the candidate is in use from here and the user tries it).
"""

from __future__ import annotations

import math
import statistics
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.schemas.tracking import (
    CalibrationEnded,
    CalibrationHint,
    CalibrationProgress,
    CalibrationStep,
    PinchQuality,
    ScreenPoint,
)
from app.tracking.calibration_session import CalibrationEvent, CalibrationSession
from app.tracking.calibration_values import Calibration, PinchThresholds, Zone
from app.tracking.detector import Hand
from app.tracking.hands import SIDES, Side
from app.tracking.pointer import INDEX_KNUCKLE, WRIST, Point, pinch_ratio

# Step 1: both hands (or the one hand) open and still.
HANDS_SECONDS = 2.0
HANDS_STILL_LIMIT = 0.04  # image fraction a knuckle may drift during the hold
OPEN_RATIO_FLOOR = 0.75  # pinch ratio from which a hand is open
# Some hands rest with the thumb near the index. Below the floor a hand still counts
# as open while its fingers are stretched: each tip clearly farther from the wrist
# than the finger's middle joint. A fist curls the tips back past that joint.
RELAXED_RATIO_FLOOR = 0.5
FINGERS = ((8, 6), (12, 10), (16, 14), (20, 18))  # (tip, middle joint), index first
STRETCH = 1.1
STRETCHED_FINGERS = 3
# MAD of normal noise is about 0.67 sigma, so MAD * 1.48 estimates sigma.
MAD_TO_SIGMA = 1.48

# Step 2: pointing at four dots, clockwise from the top left.
LEFT_TARGET, RIGHT_TARGET = 0.11, 0.89
TOP_TARGET, BOTTOM_TARGET = 0.06, 0.94
REACH_TARGETS: tuple[Point, ...] = (
    (LEFT_TARGET, TOP_TARGET),
    (RIGHT_TARGET, TOP_TARGET),
    (RIGHT_TARGET, BOTTOM_TARGET),
    (LEFT_TARGET, BOTTOM_TARGET),
)
REACH_SECONDS = 1.0
REACH_STILL_LIMIT = 0.03
# Stops one pose from filling two dots: the hand must leave the last dot first. A
# hand that has not moved this far since the last dot is resting, not pointing.
REACH_MOVE_AWAY = 0.08
# A hand this much higher than the pointing one takes over.
CLEARLY_HIGHER = 0.08
# The dots form a rectangle, so a new dot may differ this much in the direction
# it shares with an earlier one. A hand in the lap is further off than that.
DOT_ALIGN_LIMIT = 0.2
# The first dot is at the top: it only counts this far above where the hands were held.
# A pause with the hands lowered or moved apart is then never taken for a dot.
FIRST_DOT_MIN_RISE = 0.04
# A still hand that fills no dot for this long gets a hint; dots already recorded
# are dropped, because one of them may be what keeps the next from fitting.
STALL_SECONDS = 4.0
MIN_ZONE_WIDTH = 0.15
MIN_ZONE_HEIGHT = 0.12
EDGE_LIMITS = (0.02, 0.98)

# Step 3: pinches.
PINCHES_PER_HAND = 5
# A pinch starts below this share of the hand's open ratio and ends above the other.
PINCH_START = 0.75
PINCH_END = 0.88
ENTER_SHARE = 0.45  # where between closed and open a pinch is entered
RELEASE_SHARE = 0.70
ENTER_MARGIN = 0.02  # enter this far above the deepest pinch recorded
MIN_RELEASE_GAP = 0.06
MIN_GAP = 0.20  # less than this between open and closed is too unclear to use
CLEAR_GAP = 0.35
MAX_MINIMA_SPREAD = 0.25
# In step 3 the open reference follows what the hand reaches now, when that is less
# than in step 1: it was spread wider then. The level is a high percentile of the
# recent frames, so pinching in between does not pull it down.
OPEN_WINDOW_SECONDS = 3.0
OPEN_MIN_SECONDS = 1.5
OPEN_PERCENTILE = 0.9
# Pinches of the other hand, with none of the asked one, before the page says so.
WRONG_HAND_PINCHES = 2

# Step 4: smoothing. The cutoff falls as the screen jitter rises: a steady hand is
# smoothed less, and a shaky one more.
SMOOTHING_STRONG = 0.5
SMOOTHING_LIGHT = 2.0
# Jitter on the screen, as a fraction of it, that gives a cutoff of about 1.2.
SMOOTHING_REFERENCE_JITTER = 0.0037
CHECK_ITEMS = 8

# Timing that does not depend on frame counts; the camera runs at about 15 frames/s.
DROPOUT_SECONDS = 0.3  # a hand missing for less than this does not restart a hold
HOLD_WINDOW_SECONDS = 0.5  # the centre of a still hand is its median over this
UNCLEAR_SECONDS = 2.5
TIMEOUT_SECONDS = 60.0
# A false detection counts as a visible hand, so the check step also has an end.
CHECK_LIMIT_SECONDS = 180.0

_Seen = Mapping[Side, "_Reading"]  # the usable hands


@dataclass(frozen=True)
class _Reading:
    ratio: float  # pinch ratio
    point: Point  # index knuckle
    is_open: bool


@dataclass(frozen=True)
class _Sample:
    time: float
    ratio: float
    point: Point


@dataclass(frozen=True)
class _Measured:
    open_ratio: float
    jitter: Point  # noise of the knuckle in x and y, image fractions
    centre: Point  # median knuckle position


def _other(side: Side) -> Side:
    return "right" if side == "left" else "left"


def _clamp(value: float, low: float, high: float) -> float:
    return min(high, max(low, value))


def _is_open(ratio: float, hand: Hand) -> bool:
    if ratio >= OPEN_RATIO_FLOOR:
        return True
    if ratio < RELAXED_RATIO_FLOOR:
        return False
    wrist = hand.world[WRIST]
    stretched = [
        math.dist(wrist, hand.world[tip]) > STRETCH * math.dist(wrist, hand.world[joint])
        for tip, joint in FINGERS
    ]
    return stretched[0] and sum(stretched) >= STRETCHED_FINGERS


def _usable(hand: Hand) -> _Reading | None:
    """What a step needs from a hand, or None when it cannot be measured."""
    ratio = pinch_ratio(hand.world)
    point = hand.image[INDEX_KNUCKLE]
    if ratio is None or not math.isfinite(ratio):
        return None
    if not all(math.isfinite(value) for value in point):
        return None
    return _Reading(ratio, point, _is_open(ratio, hand))


def _highest(seen: _Seen) -> Side:
    """The hand raised highest in the image."""
    return min(seen, key=lambda side: seen[side].point[1])


def _spread(times: Sequence[float], values: Sequence[float]) -> float:
    """Noise left after removing a straight-line drift, measured by MAD so a jump
    does not inflate it."""
    if len(values) < 3:
        return 0.0
    mean_t, mean_v = statistics.fmean(times), statistics.fmean(values)
    var_t = sum((t - mean_t) ** 2 for t in times)
    slope = 0.0
    if var_t > 0:
        slope = sum((t - mean_t) * (v - mean_v) for t, v in zip(times, values, strict=True)) / var_t
    residuals = [v - mean_v - slope * (t - mean_t) for t, v in zip(times, values, strict=True)]
    centre = statistics.median(residuals)
    return MAD_TO_SIGMA * statistics.median(abs(r - centre) for r in residuals)


def fit_zone(dots: Sequence[Point]) -> Zone | None:
    """The mirrored zone that puts the four dots on the four targets.

    The image is unmirrored, and pointer.to_screen mirrors it, so screen left is the
    camera's right: the left dots lie further right in the image than the right dots.
    """
    top_left, top_right, bottom_right, bottom_left = dots
    left_xs = (top_left[0], bottom_left[0])
    right_xs = (top_right[0], bottom_right[0])
    top_ys = (top_left[1], top_right[1])
    bottom_ys = (bottom_left[1], bottom_right[1])
    if min(left_xs) <= max(right_xs) or max(top_ys) >= min(bottom_ys):
        return None  # the corners are not where they should be
    x_left, x_right = statistics.fmean(left_xs), statistics.fmean(right_xs)
    y_top, y_bottom = statistics.fmean(top_ys), statistics.fmean(bottom_ys)
    # Linear map from screen fraction to image coordinate, fitted on the targets and
    # extended to the screen edges (0 and 1).
    width = (x_left - x_right) / (RIGHT_TARGET - LEFT_TARGET)
    height = (y_bottom - y_top) / (BOTTOM_TARGET - TOP_TARGET)
    left = 1 - (x_left + LEFT_TARGET * width)
    top = y_top - TOP_TARGET * height
    right, bottom = left + width, top + height
    left, right = _clamp(left, *EDGE_LIMITS), _clamp(right, *EDGE_LIMITS)
    top, bottom = _clamp(top, *EDGE_LIMITS), _clamp(bottom, *EDGE_LIMITS)
    if right - left < MIN_ZONE_WIDTH or bottom - top < MIN_ZONE_HEIGHT:
        return None
    return Zone(left=left, right=right, top=top, bottom=bottom)


def _thresholds(closed: float, open_ratio: float, minima: Sequence[float]) -> PinchThresholds:
    gap = open_ratio - closed
    enter = max(closed + ENTER_SHARE * gap, max(minima) + ENTER_MARGIN)
    release = max(closed + RELEASE_SHARE * gap, enter + MIN_RELEASE_GAP)
    return PinchThresholds(enter=enter, release=release)


def _pinch_quality(gap: float, minima: Sequence[float]) -> PinchQuality:
    consistent = max(minima) - min(minima) <= MAX_MINIMA_SPREAD
    return "clear" if gap >= CLEAR_GAP and consistent else "weak"


def _min_cutoff(screen_jitter: float) -> float:
    """Falls smoothly from SMOOTHING_LIGHT (no jitter) towards SMOOTHING_STRONG.

    The formula is strong + (light - strong) / (1 + (jitter / reference)^2): it is
    continuous and monotonic, and at the reference jitter it gives about 1.2.
    """
    ratio = screen_jitter / SMOOTHING_REFERENCE_JITTER
    span = SMOOTHING_LIGHT - SMOOTHING_STRONG
    return SMOOTHING_STRONG + span / (1 + ratio * ratio)


class _Hold:
    """How long the given points have stayed within `limit` of their recent centre.

    The centre is the median of the last HOLD_WINDOW_SECONDS rather than the first
    sample, so a hand that is still settling onto a dot does not restart the hold at
    every step. MediaPipe drops single frames, so a hand missing for a short while
    keeps the hold (see DROPOUT_SECONDS); a longer gap restarts it.
    """

    def __init__(self, limit: float) -> None:
        self._limit = limit
        self._recent: dict[Side, list[tuple[float, Point]]] | None = None
        self._centre: dict[Side, Point] = {}
        self._last = 0.0
        self._gap_start: float | None = None
        self.held = 0.0

    def reset(self) -> None:
        self._recent = None
        self._centre = {}
        self._gap_start = None
        self.held = 0.0

    def observe(self, now: float, points: Mapping[Side, Point]) -> str | None:
        """Count this frame. Returns "started" or "moved" when a new hold begins."""
        # A short gap counts as held: the hand was not seen, not seen to move.
        self._gap_start = None
        restart: str | None
        if self._recent is None:
            restart = "started"
        elif self._moved(points):
            restart = "moved"
        else:
            restart = None
        if restart is None and self._recent is not None:
            self.held += now - self._last
            for side, point in points.items():
                window = self._recent[side]
                window.append((now, point))
                while now - window[0][0] > HOLD_WINDOW_SECONDS:
                    del window[0]
        else:
            self._recent = {side: [(now, point)] for side, point in points.items()}
            self.held = 0.0
        self._centre = {
            side: _median_point([point for _, point in window])
            for side, window in self._recent.items()
        }
        self._last = now
        return restart

    def missing(self, now: float) -> None:
        if self._recent is None:
            return
        if self._gap_start is None:
            self._gap_start = now
        if now - self._gap_start > DROPOUT_SECONDS:
            self.reset()

    def _moved(self, points: Mapping[Side, Point]) -> bool:
        if self._recent is None or self._recent.keys() != points.keys():
            return True
        return any(
            math.dist(points[side], self._centre[side]) > self._limit for side in points
        )


def _median_point(points: Sequence[Point]) -> Point:
    return (
        statistics.median(p[0] for p in points),
        statistics.median(p[1] for p in points),
    )


class _Session:
    """One calibration run. The state is spread over the step methods below."""

    def __init__(self, base: Calibration, hands: int) -> None:
        if hands not in (1, 2):
            raise ValueError("hands must be 1 or 2")
        self._base = base
        self._count = hands
        self._hold_hands = _Hold(HANDS_STILL_LIMIT)
        self._dwell = _Hold(REACH_STILL_LIMIT)
        self._stalls = {side: _Hold(REACH_STILL_LIMIT) for side in SIDES}
        self._reset()

    @property
    def candidate(self) -> Calibration | None:
        return self._candidate

    def redo(self) -> list[CalibrationEvent]:
        self._reset()
        return []

    def update(self, now: float, hands: Mapping[Side, Hand]) -> list[CalibrationEvent]:
        if self._ended:
            return []
        if self._since is None:
            self._since = now
        seen = {side: reading for side in hands if (reading := _usable(hands[side]))}
        self._hint = None
        self._hand = None
        self._item = 0.0
        if self._run_step(now, seen):
            self._since = now
        overdue = self._step == "check" and now - self._check_start > CHECK_LIMIT_SECONDS
        if overdue or now - self._since > TIMEOUT_SECONDS:
            self._ended = True
            return [CalibrationEnded(reason="timeout")]
        return [self._progress(seen)]

    def _reset(self) -> None:
        self._ended = False
        self._candidate: Calibration | None = None
        self._step: CalibrationStep = "hands"
        self._since: float | None = None  # last progress; last hand seen in check
        self._check_start = 0.0
        self._best = 0.0  # most held time for the current item; in reach, most dots
        self._unclear_until = -math.inf
        self._hint: CalibrationHint | None = None
        self._hand: Side | None = None
        self._item = 0.0
        self._lock: Side | None = None  # the one hand used in hands mode
        self._pointer: Side | None = None  # the hand that pointed last
        self._pointer_gap: float | None = None  # when the pointing hand went missing
        self._flip = False  # True when MediaPipe's labels put the hands the wrong way
        self._readings: dict[Side, list[_Sample]] = {}
        self._measured: dict[Side, _Measured] = {}
        self._sides: tuple[Side, ...] = ()
        self._dots: list[Point] = []
        self._home: dict[Side, Point] = {}  # where each hand was held in step 1
        self._anchors: dict[Side, Point] = {}  # where each was at the last dot
        self._dwell_points: list[Point] = []
        self._zone: Zone | None = None
        self._side_index = 0
        self._retried: set[Side] = set()
        self._pinch_results: dict[Side, tuple[PinchThresholds, PinchQuality | None]] = {}
        self._recent_ratios: dict[Side, deque[tuple[float, float]]] = {}
        self._open_level: dict[Side, float] = {}
        self._hold_hands.reset()
        self._dwell.reset()
        self._clear_stalls()
        self._clear_pinches()

    def _run_step(self, now: float, seen: _Seen) -> bool:
        """True when the step made progress; a held maximum, a dot, a pinch or a new step."""
        if self._step == "hands":
            return self._hands_step(now, seen)
        if self._step == "reach":
            return self._reach_step(now, seen)
        if self._step == "pinch":
            return self._pinch_step(now, seen)
        if seen:
            self._since = now  # check: a visible hand keeps the run alive
        return False

    def _enter(self, step: CalibrationStep) -> None:
        self._step = step
        self._best = 0.0

    def _held_progress(self, held: float) -> bool:
        if held > self._best + 1e-9:
            self._best = held
            return True
        return False

    # Step 1: hands

    def _hands_step(self, now: float, seen: _Seen) -> bool:
        keys = self._hands_in_use(seen)
        if keys is None:
            self._hold_hands.missing(now)
            self._hint = "show_hands"
            return False
        points = {side: seen[side].point for side in keys}
        if not all(seen[side].is_open for side in keys):
            self._hint = "open_hand"
            self._hold_hands.reset()
            self._readings.clear()
            return False
        restart = self._hold_hands.observe(now, points)
        if restart is not None:
            self._readings.clear()
        if restart == "moved":
            self._hint = "hold_still"
        for side in keys:
            sample = _Sample(now, seen[side].ratio, points[side])
            self._readings.setdefault(side, []).append(sample)
        self._item = min(1.0, self._hold_hands.held / HANDS_SECONDS)
        if self._hold_hands.held >= HANDS_SECONDS:
            self._finish_hands()
            return True
        return self._held_progress(self._hold_hands.held)

    def _hands_in_use(self, seen: _Seen) -> tuple[Side, ...] | None:
        if self._count == 2:
            return SIDES if all(side in seen for side in SIDES) else None
        if not seen:
            return None
        # One hand: follow whichever is highest, so a second hand cannot flicker in.
        if self._lock not in seen:
            self._lock = _highest(seen)
        self._hand = self._lock
        return (self._lock,)

    def _finish_hands(self) -> None:
        raw = {side: self._measure(samples) for side, samples in self._readings.items()}
        # MediaPipe's label is only a guess. The user's right hand is on the image's
        # left when the hands are uncrossed, so the hand with the smaller x is the
        # right hand. If the labels say otherwise, the labels are swapped.
        self._flip = self._count == 2 and raw["left"].centre[0] < raw["right"].centre[0]
        self._home = {side: m.centre for side, m in raw.items()}
        self._anchors = dict(self._home)
        self._measured = {self._translate(side): m for side, m in raw.items()}
        self._sides = tuple(side for side in SIDES if side in self._measured)
        self._enter("reach")

    def _measure(self, samples: Sequence[_Sample]) -> _Measured:
        times = [s.time for s in samples]
        xs = [s.point[0] for s in samples]
        ys = [s.point[1] for s in samples]
        return _Measured(
            open_ratio=statistics.median(s.ratio for s in samples),
            jitter=(_spread(times, xs), _spread(times, ys)),
            centre=(statistics.median(xs), statistics.median(ys)),
        )

    def _translate(self, side: Side) -> Side:
        """Between what the pipeline calls a side and the user's physical side.

        The pipeline keeps the base labels until the check step, so while measuring
        the key and the physical side can differ. Flipping twice is the identity, so
        the same function converts either way.
        """
        return _other(side) if self._flip else side

    # Step 2: reach

    def _reach_step(self, now: float, seen: _Seen) -> bool:
        if now < self._unclear_until:
            self._hint = "too_unclear"
            return False
        pointer = self._choose_pointer(now, seen) if seen else None
        if pointer is None:
            self._dwell.missing(now)
            if not seen:
                self._hint = "show_hands"
        else:
            self._point(now, seen, pointer)
        if self._dwell.held >= REACH_SECONDS:
            self._record_dot(seen)
            if len(self._dots) == len(REACH_TARGETS):
                self._finish_reach(now)
        elif self._stalled(now, seen):
            if self._dots:
                self._restart_reach(now)
            else:
                self._hint = "reach_up"
        # Only getting further than ever counts, or a user whose reach never fits
        # would go round for ever without the run timing out.
        # In quarters of a dot: a later attempt that gets one frame further is no news.
        quarters = math.floor(4 * self._dwell.held / REACH_SECONDS)
        return self._held_progress(len(self._dots) + quarters / 4)

    def _point(self, now: float, seen: _Seen, pointer: Side) -> None:
        self._hand = self._translate(pointer)
        point = seen[pointer].point
        restart = self._dwell.observe(now, {pointer: point})
        if restart is not None:
            self._dwell_points.clear()
        if restart == "moved":
            self._hint = "hold_still"
        self._dwell_points.append(point)
        self._item = min(1.0, self._dwell.held / REACH_SECONDS)

    def _choose_pointer(self, now: float, seen: _Seen) -> Side | None:
        """The hand that points at the current dot, if any does.

        Only a hand that could be on the dot counts, see _fits. Of those the last
        pointer stays, unless the other is clearly higher.
        """
        fits = {side: seen[side] for side in seen if self._fits(side, seen)}
        last = self._pointer
        if last in seen:
            self._pointer_gap = None
        elif last is not None:
            # A brief dropout of the pointing hand must not hand over the job.
            if self._pointer_gap is None:
                self._pointer_gap = now
            if now - self._pointer_gap <= DROPOUT_SECONDS:
                return None
        if not fits:
            return None
        chosen = _highest(fits)
        if last in fits and fits[last].point[1] - fits[chosen].point[1] < CLEARLY_HIGHER:
            chosen = last
        self._pointer = chosen
        return chosen

    def _fits(self, side: Side, seen: _Seen) -> bool:
        x, y = seen[side].point
        if not self._dots:
            top = min(home[1] for home in self._home.values())
            return top - y >= FIRST_DOT_MIN_RISE
        anchor = self._anchors.get(side)
        if anchor is not None and math.dist((x, y), anchor) < REACH_MOVE_AWAY:
            return False  # has not moved: resting, or still on the last dot
        last_x, last_y = self._dots[-1]
        # Screen right is image left: the pointer mirrors.
        if len(self._dots) == 1:
            return last_x - x >= REACH_MOVE_AWAY and abs(y - last_y) <= DOT_ALIGN_LIMIT
        if len(self._dots) == 2:
            return y - last_y >= REACH_MOVE_AWAY and abs(x - last_x) <= DOT_ALIGN_LIMIT
        first_x = self._dots[0][0]
        return (
            x - last_x >= REACH_MOVE_AWAY
            and abs(y - last_y) <= DOT_ALIGN_LIMIT
            and abs(x - first_x) <= DOT_ALIGN_LIMIT
        )

    def _stalled(self, now: float, seen: _Seen) -> bool:
        """True while the raised hand holds still without filling a dot."""
        for side, stall in self._stalls.items():
            if side in seen:
                stall.observe(now, {side: seen[side].point})
            else:
                stall.missing(now)
        # Longer than a flicker at the edge of where a dot can be.
        if self._dwell.held >= DROPOUT_SECONDS:
            self._clear_stalls()  # a dot is being filled
            return False
        return bool(seen) and self._stalls[_highest(seen)].held >= STALL_SECONDS

    def _clear_stalls(self) -> None:
        for stall in self._stalls.values():
            stall.reset()

    def _record_dot(self, seen: _Seen) -> None:
        xs = [p[0] for p in self._dwell_points]
        ys = [p[1] for p in self._dwell_points]
        self._dots.append((statistics.median(xs), statistics.median(ys)))
        self._anchors.update({side: seen[side].point for side in seen})
        self._clear_dwell()

    def _clear_dwell(self) -> None:
        self._dwell.reset()
        self._clear_stalls()
        self._dwell_points.clear()

    def _finish_reach(self, now: float) -> None:
        zone = fit_zone(self._dots)
        if zone is None:
            self._restart_reach(now)
            return
        self._zone = zone
        self._clear_pinches()
        self._enter("pinch")

    def _restart_reach(self, now: float) -> None:
        self._dots.clear()
        self._anchors = dict(self._home)
        self._clear_dwell()
        self._unclear_until = now + UNCLEAR_SECONDS

    # Step 3: pinch

    def _pinch_step(self, now: float, seen: _Seen) -> bool:
        if now < self._unclear_until:
            self._hint = "too_unclear"
            return False
        side = self._sides[self._side_index]
        self._hand = side
        self._follow_open(now, seen)
        wrong_hand = self._watch_other_hand(side, seen)
        reading = seen.get(self._translate(side))
        if reading is None:
            self._hint = "wrong_hand" if wrong_hand else "show_hands"
            return False
        ratio = reading.ratio
        open_ratio = self._open_reference(side)
        # Thresholds come from this hand's own open ratio, not from fixed numbers.
        pinch_below = PINCH_START * open_ratio
        open_above = PINCH_END * open_ratio
        if self._pinch_state == "open_needed":
            if ratio >= open_above:
                self._pinch_state = "open"
            else:
                self._hint = "open_hand"
            if wrong_hand:
                self._hint = "wrong_hand"
            return False
        if self._pinch_state == "open":
            if wrong_hand:
                self._hint = "wrong_hand"
            if ratio < pinch_below:
                self._pinch_state = "closed"
                self._low = ratio
            elif ratio >= open_above and self._minima:
                # Only between pinches: the idle time before the first one is not the
                # open ratio the user shows while pinching.
                self._open_samples.append(ratio)
            return False
        self._low = min(self._low, ratio)
        if ratio < open_above:
            return False
        self._pinch_state = "open"
        self._minima.append(self._low)
        if len(self._minima) == PINCHES_PER_HAND:
            self._finish_side(now, side)
        return True

    def _follow_open(self, now: float, seen: _Seen) -> None:
        """Notes how far each hand opens now. Both hands are followed, so the second
        one is ready when its turn comes."""
        for side in self._sides:
            reading = seen.get(self._translate(side))
            if reading is None:
                continue
            recent = self._recent_ratios.setdefault(side, deque())
            recent.append((now, reading.ratio))
            while recent[0][0] < now - OPEN_WINDOW_SECONDS:
                recent.popleft()
            if now - recent[0][0] < OPEN_MIN_SECONDS:
                continue
            ratios = sorted(ratio for _, ratio in recent)
            level = ratios[int(OPEN_PERCENTILE * (len(ratios) - 1))]
            if level >= OPEN_RATIO_FLOOR:  # never learnt from a held pinch
                self._open_level[side] = level

    def _open_reference(self, side: Side) -> float:
        """The hand's open ratio from step 1, or what it reaches now when a pinch
        could never end against the step 1 value."""
        measured = self._measured[side].open_ratio
        level = self._open_level.get(side, measured)
        return level if level < PINCH_END * measured else measured

    def _watch_other_hand(self, side: Side, seen: _Seen) -> bool:
        """True when the other hand is pinched instead, as with hands crossed in
        step 1. Only said, not acted on: it may also be a mistake of the user."""
        other = _other(side)
        reading = seen.get(self._translate(other))
        if self._minima or other not in self._measured or reading is None:
            return not self._minima and self._other_pinches >= WRONG_HAND_PINCHES
        open_ratio = self._measured[other].open_ratio
        if reading.ratio < PINCH_START * open_ratio:
            self._other_closed = True
        elif self._other_closed and reading.ratio >= PINCH_END * open_ratio:
            self._other_closed = False
            self._other_pinches += 1
        return self._other_pinches >= WRONG_HAND_PINCHES

    def _clear_pinches(self) -> None:
        self._pinch_state = "open_needed"
        self._minima: list[float] = []
        self._open_samples: list[float] = []
        self._low = 0.0
        self._other_closed = False
        self._other_pinches = 0

    def _restart_side(self, now: float) -> None:
        self._clear_pinches()
        self._unclear_until = now + UNCLEAR_SECONDS

    def _finish_side(self, now: float, side: Side) -> None:
        closed = statistics.median(self._minima)
        open_ratio = (
            statistics.median(self._open_samples)
            if self._open_samples
            else self._open_reference(side)
        )
        gap = open_ratio - closed
        if gap < MIN_GAP and side not in self._retried:
            self._retried.add(side)
            self._restart_side(now)
            return
        if gap < MIN_GAP:
            # Second attempt is still unclear: keep what this hand already uses.
            pinch, quality = self._base_pinch(side), "weak"
        else:
            pinch = _thresholds(closed, open_ratio, self._minima)
            quality = _pinch_quality(gap, self._minima)
        self._pinch_results[side] = (pinch, quality)
        self._side_index += 1
        self._clear_pinches()
        if self._side_index == len(self._sides):
            self._start_check(now)

    def _base_pinch(self, side: Side) -> PinchThresholds:
        key = self._translate(side)
        return self._base.left_pinch if key == "left" else self._base.right_pinch

    # Step 4: check

    def _start_check(self, now: float) -> None:
        self._candidate = self._build_candidate()
        self._enter("check")
        self._since = self._check_start = now

    def _build_candidate(self) -> Calibration:
        if self._zone is None:
            raise RuntimeError("the zone must be measured before the check step")
        results = dict(self._pinch_results)
        if len(self._sides) == 1:
            only = self._sides[0]
            results[_other(only)] = (results[only][0], None)
        left, right = results["left"], results["right"]
        return Calibration(
            zone=self._zone,
            min_cutoff=_min_cutoff(self._screen_jitter()),
            beta=self._base.beta,
            left_pinch=left[0],
            right_pinch=right[0],
            left_quality=left[1],
            right_quality=right[1],
            # The candidate's keys are the physical sides. The camera rebuilds its
            # assigner when the candidate arrives, so the flip applies from here on.
            swap_labels=self._base.swap_labels != self._flip,
            calibrated_at=None,
        )

    def _screen_jitter(self) -> float:
        if self._zone is None:
            raise RuntimeError("the zone must be measured before the check step")
        width = self._zone.right - self._zone.left
        height = self._zone.bottom - self._zone.top
        return max(
            max(x / width, y / height) for x, y in (m.jitter for m in self._measured.values())
        )

    # Progress for the page

    def _progress(self, seen: _Seen) -> CalibrationProgress:
        index, total = self._items()
        return CalibrationProgress(
            step=self._step,
            hand=self._hand,
            index=index,
            total=total,
            progress=_clamp(self._item, 0.0, 1.0),
            target=self._target(),
            hint=self._hint,
            left_seen=self._translate("left") in seen,
            right_seen=self._translate("right") in seen,
        )

    def _items(self) -> tuple[int, int]:
        if self._step == "reach":
            return len(self._dots), len(REACH_TARGETS)
        if self._step == "pinch":
            return len(self._minima), PINCHES_PER_HAND
        if self._step == "check":
            return 0, CHECK_ITEMS
        return 0, 1

    def _target(self) -> ScreenPoint | None:
        if self._step != "reach" or len(self._dots) >= len(REACH_TARGETS):
            return None
        x, y = REACH_TARGETS[len(self._dots)]
        return ScreenPoint(x=x, y=y)


def create_session(base: Calibration, hands: int) -> CalibrationSession:
    """A new run for one camera; `base` is what the pointers use now."""
    return _Session(base, hands)
