import pytest

from app.tracking.detector import next_timestamp_ms
from tools import measure_tracking as mt


def hand(overrides: dict[int, tuple[float, float]]) -> list[tuple[float, float]]:
    points = [(0.5, 0.5)] * 21
    for index, point in overrides.items():
        points[index] = point
    return points


def test_pinch_ratio_uses_pixels_on_a_non_square_image() -> None:
    # Thumb-index is horizontal, hand size vertical: equal in normalised units.
    landmarks = hand({0: (0.5, 0.7), 9: (0.5, 0.5), 4: (0.3, 0.3), 8: (0.5, 0.3)})
    assert mt.pinch_ratio(landmarks, 640, 480) == pytest.approx(128 / 96)


def test_pinch_ratio_is_none_without_hand_size() -> None:
    assert mt.pinch_ratio(hand({}), 640, 480) is None


def test_noise_between_thresholds_counts_one_per_pinch() -> None:
    one_pinch = [1.0, 0.45, 0.35, 0.2, 0.35, 0.45, 0.28, None, 0.2, 0.5, 0.9]
    assert mt.count_pinches(one_pinch * 3, enter=0.3, release=0.6) == 3


def test_thresholds_sit_inside_the_gap() -> None:
    thresholds = mt.pinch_thresholds([1.0] * 20, [0.2] * 20)
    assert thresholds == pytest.approx((0.4, 0.6))


def test_thresholds_need_separable_poses_and_enough_samples() -> None:
    assert mt.pinch_thresholds([0.3] * 20, [0.4] * 20) is None
    assert mt.pinch_thresholds([1.0] * 2, [0.2] * 2) is None


def test_percentile_interpolates() -> None:
    assert mt.percentile([4, 1, 3, 2], 50) == pytest.approx(2.5)


def test_empty_input_does_not_crash() -> None:
    assert mt.percentile([], 95) is None
    assert mt.jitter_px([]) is None
    assert mt.count_pinches([], 0.3, 0.6) == 0
    block = mt.format_block([], mt.RunInfo(), {"Python": "x"}, "", 4)
    assert "VERDICT: NOT MEASURED" in block


def test_timestamps_strictly_increase() -> None:
    assert next_timestamp_ms(100, 100) == 101
    assert next_timestamp_ms(200, 101) == 200


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("0.10.32", False),
        ("0.10.35", True),
        ("1.5.0", True),
        ("unknown", True),
    ],
)
def test_warns_only_for_builds_with_the_usage_uploader(version: str, expected: bool) -> None:
    assert mt.sends_usage_statistics(version) is expected


def test_3d_ratio_does_not_change_when_the_hand_points_at_the_camera() -> None:
    upright = [(0.0, 0.0, 0.0)] * 21
    upright[9], upright[4], upright[8] = (0, 0.1, 0), (0.02, 0.15, 0), (0, 0.15, 0)
    towards = [(x, 0.0, y) for x, y, _ in upright]  # rotated a quarter turn
    assert mt.pinch_ratio_3d(upright) == pytest.approx(0.2)
    assert mt.pinch_ratio_3d(towards) == pytest.approx(0.2)
