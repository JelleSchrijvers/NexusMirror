import math
import random
import statistics

import pytest

from app.tracking.pointer import (
    HandPointerTracker,
    OneEuroFilter,
    PointerConfig,
    PointerOutput,
    pinch_ratio,
    to_screen,
)

OPEN = 1.2
CLOSED = 0.4


def hand(x: float = 0.5, y: float = 0.5, ratio: float = OPEN):
    """21 landmarks; the index knuckle sits at (x, y), hand size is 1."""
    image = [(0.5, 0.5)] * 21
    image[5] = (x, y)
    world = [(0.0, 0.0, 0.0)] * 21
    world[9] = (0.0, 1.0, 0.0)
    world[8] = (ratio, 0.0, 0.0)
    return image, world


def step(tracker, now, *, x=0.5, y=0.5, ratio=OPEN) -> PointerOutput:
    image, world = hand(x, y, ratio)
    return tracker.update(now, image, world)


def no_hand(tracker, now) -> PointerOutput:
    return tracker.update(now, None, None)


def test_camera_corners_map_to_screen_edges_with_mirror():
    cfg = PointerConfig()
    assert to_screen(0.8, 0.15, cfg) == pytest.approx((0.0, 0.0))
    assert to_screen(0.2, 0.70, cfg) == pytest.approx((1.0, 1.0))


def test_mirror_puts_camera_left_on_screen_right():
    cfg = PointerConfig()
    left, _ = to_screen(0.3, 0.4, cfg)
    right, _ = to_screen(0.7, 0.4, cfg)
    assert left > 0.5 > right
    assert left == pytest.approx(1 - right)


def test_positions_outside_zone_are_clamped():
    cfg = PointerConfig()
    assert to_screen(0.0, 0.0, cfg) == pytest.approx((1.0, 0.0))
    assert to_screen(1.0, 1.0, cfg) == pytest.approx((0.0, 1.0))


def test_pinch_ratio_uses_3d_distances_and_handles_zero_hand_size():
    _, world = hand(ratio=0.5)
    assert pinch_ratio(world) == pytest.approx(0.5)
    flat = [(0.0, 0.0, 0.0)] * 21
    assert pinch_ratio(flat) is None


def test_config_rejects_release_not_above_enter():
    with pytest.raises(ValueError):
        PointerConfig(pinch_enter=0.9, pinch_release=0.8)


def test_filter_damps_noise_at_rest():
    rng = random.Random(0)
    smoother = OneEuroFilter(min_cutoff=1.2, beta=4.0)
    raw, out = [], []
    for i in range(150):
        value = 0.5 + rng.gauss(0, 0.01)
        raw.append(value)
        out.append(smoother.filter(value, i / 15))
    assert statistics.pstdev(out[30:]) < 0.7 * statistics.pstdev(raw[30:])


def test_filter_follows_fast_move_within_a_fifth_of_a_second():
    smoother = OneEuroFilter(min_cutoff=1.2, beta=4.0)
    for i in range(10):
        smoother.filter(0.0, i / 15)
    t0 = 10 / 15
    smoother.filter(1.0, t0)
    assert smoother.filter(1.0, t0 + 0.2) > 0.95


def test_filter_ignores_repeated_timestamp():
    smoother = OneEuroFilter(min_cutoff=1.2, beta=4.0)
    smoother.filter(0.0, 0.0)
    before = smoother.filter(1.0, 0.1)
    assert smoother.filter(5.0, 0.1) == before


def test_hand_becomes_visible_only_after_appear_delay():
    tracker = HandPointerTracker()
    assert not step(tracker, 0.0).visible
    assert not step(tracker, 0.1).visible
    assert step(tracker, 0.2).visible


def test_short_gap_keeps_frozen_position_visible():
    tracker = HandPointerTracker()
    for i in range(11):
        last = step(tracker, i / 10, x=0.5, y=0.5)
    gap = no_hand(tracker, 1.1)
    assert gap.visible
    assert (gap.x, gap.y) == pytest.approx((last.x, last.y))
    assert no_hand(tracker, 1.2).visible


def test_long_gap_hides_pointer_and_needs_a_new_appearance():
    tracker = HandPointerTracker()
    for i in range(11):
        step(tracker, i / 10)
    assert not no_hand(tracker, 1.8).visible
    assert not step(tracker, 1.9).visible
    assert step(tracker, 2.1).visible


def test_noisy_pinch_clicks_exactly_once():
    tracker = HandPointerTracker()
    for i in range(6):
        step(tracker, i / 10, ratio=OPEN)
    clicks = []
    noisy = [0.62, 0.78, 0.66, 0.80, 0.71, 0.60, 0.75, 0.68]
    for i, ratio in enumerate(noisy, start=6):
        out = step(tracker, i / 10, ratio=ratio)
        if out.clicked is not None:
            clicks.append(out.clicked)
    assert len(clicks) == 1
    step(tracker, 1.4, ratio=OPEN)
    assert step(tracker, 1.5, ratio=CLOSED).clicked is not None


def test_hand_that_appears_closed_does_not_click():
    tracker = HandPointerTracker()
    clicks = [step(tracker, i / 10, ratio=CLOSED).clicked for i in range(16)]
    assert all(c is None for c in clicks)
    step(tracker, 1.6, ratio=OPEN)
    assert step(tracker, 1.7, ratio=CLOSED).clicked is not None


def test_click_uses_position_from_lookback():
    tracker = HandPointerTracker()
    outputs = {}
    for i in range(10):
        out = step(tracker, i / 10, x=0.3 + 0.01 * i, ratio=OPEN)
        outputs[i / 10] = out
    click = step(tracker, 1.0, x=0.45, ratio=CLOSED)
    # Lookback is 0.12 s, so the latest frame at or before 0.88 s is the 0.8 s one.
    expected = outputs[0.8]
    assert click.clicked == pytest.approx((expected.x, expected.y))


def test_pointer_is_frozen_while_pinched_and_resumes_after_release():
    tracker = HandPointerTracker()
    for i in range(10):
        step(tracker, i / 10, x=0.5, ratio=OPEN)
    click = step(tracker, 1.0, x=0.5, ratio=CLOSED)
    for i, x in enumerate([0.55, 0.6, 0.65, 0.7], start=11):
        out = step(tracker, i / 10, x=x, ratio=CLOSED)
        assert out.pinched
        assert (out.x, out.y) == pytest.approx(click.clicked)
    frozen = click.clicked
    raw = to_screen(0.7, 0.5, PointerConfig())
    released = step(tracker, 1.5, x=0.7, ratio=OPEN)
    assert not released.pinched
    assert released.clicked is None
    # The first move after release must lie between the frozen point and the raw
    # position, not overshoot or jump past it.
    assert abs(released.x - frozen[0]) <= abs(raw[0] - frozen[0]) + 1e-9


def test_pinch_survives_short_gap_without_second_click():
    tracker = HandPointerTracker()
    for i in range(6):
        step(tracker, i / 10, ratio=OPEN)
    assert step(tracker, 0.6, ratio=CLOSED).clicked is not None
    assert no_hand(tracker, 0.7).pinched
    out = step(tracker, 0.8, ratio=CLOSED)
    assert out.pinched and out.clicked is None


def test_outputs_stay_finite_and_on_screen_for_random_input():
    rng = random.Random(1)
    tracker = HandPointerTracker()
    now = 0.0
    for _ in range(3000):
        now += rng.choice([0.0, 0.05, 0.1, 0.1, 0.4, 0.9])
        if rng.random() < 0.2:
            out = tracker.update(now, None, None)
        else:
            image = [(rng.random(), rng.random()) for _ in range(21)]
            world = [
                (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))
                for _ in range(21)
            ]
            out = tracker.update(now, image, world)
        for value in (out.x, out.y):
            assert math.isfinite(value)
            assert 0.0 <= value <= 1.0


def test_a_repeated_timestamp_does_not_repeat_the_click() -> None:
    tracker = HandPointerTracker()
    image = [(0.5, 0.45)] * 21
    open_hand = [(0.0, 0.0, 0.0)] * 21
    open_hand[9], open_hand[4] = (0.0, 0.1, 0.0), (0.2, 0.0, 0.0)
    pinch = list(open_hand)
    pinch[4] = (0.0, 0.0, 0.0)
    for step in range(5):
        tracker.update(step / 10, image, open_hand)
    assert tracker.update(0.5, image, pinch).clicked is not None
    assert tracker.update(0.5, image, pinch).clicked is None


def test_fingers_that_closed_during_a_gap_do_not_click_until_opened() -> None:
    tracker = HandPointerTracker()
    for i in range(10):
        step(tracker, i / 15, ratio=OPEN)
    no_hand(tracker, 0.8)
    closed = [step(tracker, 0.95 + i / 15, ratio=CLOSED) for i in range(5)]
    assert closed[0].visible
    assert all(out.clicked is None for out in closed)
    step(tracker, 1.3, ratio=OPEN)
    assert step(tracker, 1.4, ratio=CLOSED).clicked is not None


def test_a_frame_missed_while_pinching_does_not_lose_the_click() -> None:
    tracker = HandPointerTracker()
    for i in range(10):
        step(tracker, i / 15, ratio=OPEN)
    no_hand(tracker, 10 / 15)
    clicks = [step(tracker, (11 + i) / 15, ratio=CLOSED).clicked for i in range(4)]
    assert sum(click is not None for click in clicks) == 1
