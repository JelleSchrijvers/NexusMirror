import pytest

from app.tracking.detector import Hand
from app.tracking.hands import FORGET_SECONDS, HandAssigner

FRAME = 1 / 15


def hand(x: float, label: str | None, y: float = 0.5, score: float = 0.9) -> Hand:
    image = [(x, y)] * 21
    image[0] = (x, y + 0.15)  # wrist below the knuckle
    return Hand(image, [(0.0, 0.0, 0.0)] * 21, label, score)


# With swapped labels, "Right" is the user's left hand; it is on the camera's right.
def left(x: float = 0.7, **options) -> Hand:
    return hand(x, "Right", **options)


def right(x: float = 0.3, **options) -> Hand:
    return hand(x, "Left", **options)


def xs(assigned: dict) -> dict[str, float]:
    return {side: found.image[5][0] for side, found in assigned.items()}


def test_new_hands_follow_the_label_and_the_swap_setting() -> None:
    assert xs(HandAssigner().assign(0, [left(), right()])) == {
        "left": 0.7,
        "right": 0.3,
    }
    assert xs(HandAssigner(swap_labels=False).assign(0, [left()])) == {"right": 0.7}


def test_list_order_does_not_matter() -> None:
    assigner = HandAssigner()
    for i in range(10):
        pair = [left(), right()]
        found = assigner.assign(i * FRAME, pair[::-1] if i % 2 else pair)
        assert xs(found) == {"left": 0.7, "right": 0.3}


def test_a_flipped_label_does_not_move_a_known_hand() -> None:
    assigner = HandAssigner()
    assigner.assign(0, [left(), right()])
    flipped = assigner.assign(FRAME, [hand(0.71, "Left"), hand(0.3, "Right")])
    assert xs(flipped) == {"left": 0.71, "right": 0.3}
    assert xs(assigner.assign(2 * FRAME, [hand(0.72, "Left")])) == {"left": 0.72}


def test_crossing_hands_keep_their_side() -> None:
    assigner = HandAssigner()
    for i in range(13):
        # They pass each other at different heights and swap places.
        a, b = 0.8 - 0.05 * i, 0.2 + 0.05 * i
        found = assigner.assign(
            i * FRAME, [right(b, y=0.45), left(a, y=0.55)]
        )
        assert xs(found) == pytest.approx({"left": a, "right": b}), i


def test_two_detections_of_one_hand_count_once() -> None:
    assigner = HandAssigner()
    assigner.assign(0, [right()])
    ghost = hand(0.31, "Right", score=0.6)
    assert xs(assigner.assign(FRAME, [ghost, right()])) == {"right": 0.3}


def test_never_two_hands_on_one_side() -> None:
    found = HandAssigner().assign(
        0, [hand(0.3, "Left", score=0.7), hand(0.7, "Left", score=0.95)]
    )
    assert xs(found) == {"right": 0.7, "left": 0.3}


def test_a_hand_that_leaves_and_returns_is_recognised() -> None:
    assigner = HandAssigner()
    assigner.assign(0, [left(), right()])
    for i in range(1, 30):
        assert xs(assigner.assign(i * FRAME, [right()])) == {"right": 0.3}
    assert 29 * FRAME > FORGET_SECONDS
    assert xs(assigner.assign(30 * FRAME, [right(), left(0.6)])) == {
        "left": 0.6,
        "right": 0.3,
    }


def test_a_short_loss_keeps_the_side_despite_a_wrong_label() -> None:
    assigner = HandAssigner()
    assigner.assign(0, [left()])
    assigner.assign(FRAME, [])
    assert xs(assigner.assign(3 * FRAME, [hand(0.72, "Left")])) == {"left": 0.72}


def test_a_hand_far_from_the_known_one_goes_by_its_label() -> None:
    assigner = HandAssigner()
    assigner.assign(0, [left(0.9)])
    assert xs(assigner.assign(FRAME, [right(0.2)])) == {"right": 0.2}


def test_a_jumping_hand_does_not_make_the_other_one_change_sides() -> None:
    assigner = HandAssigner()
    assigner.assign(0, [left(0.8), right(0.55)])
    # The left one jumps next to the right one, which stays where it was.
    found = assigner.assign(FRAME, [right(0.55), left(0.45, y=0.45)])
    assert xs(found) == {"left": 0.45, "right": 0.55}


def test_broken_positions_and_extra_hands_are_dropped() -> None:
    assert HandAssigner().assign(0, [hand(float("nan"), "Left")]) == {}
    three = [hand(x, "Left") for x in (0.1, 0.5, 0.9)]
    assert len(HandAssigner().assign(0, three)) == 2
