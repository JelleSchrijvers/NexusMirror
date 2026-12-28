"""Which detection is the user's left hand and which the right one.

MediaPipe promises no order in its list, and its left/right label can flip for a
frame, above all when hands cross. So the label only decides for a new hand;
after that a hand keeps its side by being where it was a moment ago.

Positions are fractions of the camera image. No MediaPipe, OpenCV or numpy.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import permutations
from typing import Literal

from app.tracking.detector import Hand
from app.tracking.pointer import INDEX_KNUCKLE, WRIST, Point

Side = Literal["left", "right"]
SIDES: tuple[Side, Side] = ("left", "right")

# Assumption, not yet confirmed on the real camera: MediaPipe labels handedness as
# if the image were a mirrored selfie. Camera frames here are not mirrored, so its
# "Left" is the user's right hand. The calibration checks this.
SWAP_LABELS = True

# How far a knuckle can plausibly travel between two processed frames.
MAX_JUMP = 0.25
# Outlives PointerConfig.lost_seconds, so a short loss does not change sides.
FORGET_SECONDS = 0.6
# Two detections of one physical hand lie almost on top of each other. The wrist
# must match too: crossing hands can share a knuckle position, but not the arm.
DUPLICATE_DISTANCE = 0.05
# A guess at where the hand is now is only good for a short moment.
MAX_PREDICT_SECONDS = 0.2


@dataclass
class _Track:
    position: Point
    velocity: Point
    seen: float

    def predict(self, now: float) -> Point:
        dt = min(now - self.seen, MAX_PREDICT_SECONDS)
        return (
            self.position[0] + self.velocity[0] * dt,
            self.position[1] + self.velocity[1] * dt,
        )


class HandAssigner:
    def __init__(self, swap_labels: bool = SWAP_LABELS) -> None:
        self._swap_labels = swap_labels
        self._tracks: dict[Side, _Track] = {}

    def reset(self) -> None:
        self._tracks.clear()

    def labelled_side(self, hand: Hand) -> Side | None:
        if hand.label not in ("Left", "Right"):
            return None
        is_left = (hand.label == "Left") != self._swap_labels
        return "left" if is_left else "right"

    def assign(self, now: float, hands: Sequence[Hand]) -> dict[Side, Hand]:
        """At most one hand per side; call it for every frame, also without hands."""
        self._tracks = {
            side: track
            for side, track in self._tracks.items()
            if now - track.seen <= FORGET_SECONDS
        }
        found = self._distinct(hands)
        if not found:
            return {}
        sides = min(
            permutations(SIDES, len(found)),
            key=lambda choice: self._cost(now, found, choice),
        )
        for side, hand in zip(sides, found):
            self._follow(side, hand.image[INDEX_KNUCKLE], now)
        return {side: hand for side, hand in zip(sides, found)}

    def _distinct(self, hands: Sequence[Hand]) -> list[Hand]:
        kept: list[Hand] = []
        for hand in sorted(hands, key=lambda h: h.score, reverse=True):
            if len(kept) == len(SIDES):
                break
            points = (hand.image[INDEX_KNUCKLE], hand.image[WRIST])
            if not all(math.isfinite(v) for point in points for v in point):
                continue
            if any(
                math.dist(points[0], other.image[INDEX_KNUCKLE]) < DUPLICATE_DISTANCE
                and math.dist(points[1], other.image[WRIST]) < DUPLICATE_DISTANCE
                for other in kept
            ):
                continue
            kept.append(hand)
        return kept

    def _cost(
        self, now: float, hands: Sequence[Hand], sides: Sequence[Side]
    ) -> tuple[float, float]:
        """Lower is better: move known hands as little as possible, then trust labels."""
        distance, label_score = 0.0, 0.0
        for side, hand in zip(sides, hands):
            distance += self._step(now, side, hand.image[INDEX_KNUCKLE])
            if self.labelled_side(hand) == side:
                label_score += hand.score
        return distance, -label_score

    def _step(self, now: float, side: Side, position: Point) -> float:
        # Capped, and a side without a hand counts as the cap: one hand that jumps
        # must not make the other one change sides.
        track = self._tracks.get(side)
        if track is None:
            return MAX_JUMP
        predicted = math.dist(position, track.predict(now))
        if predicted <= MAX_JUMP:
            return predicted
        return min(math.dist(position, track.position), MAX_JUMP)

    def _follow(self, side: Side, position: Point, now: float) -> None:
        track = self._tracks.get(side)
        velocity = (0.0, 0.0)
        if (
            track is not None
            and now > track.seen
            and math.dist(position, track.position) <= MAX_JUMP
        ):
            dt = now - track.seen
            velocity = (
                (position[0] - track.position[0]) / dt,
                (position[1] - track.position[1]) / dt,
            )
        self._tracks[side] = _Track(position, velocity, now)
