"""The hands in one camera frame, with MediaPipe's hand landmarker.

Shared by the camera source and tools/measure_tracking.py. OpenCV and MediaPipe
are passed in, so importing this module works without them.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.tracking.pointer import Point, Point3D

# Above MediaPipe's 0.5: a cursor that appears without a hand is worse than one
# that appears a moment later.
MIN_CONFIDENCE = 0.7
INFERENCE_WIDTH = 640


@dataclass(frozen=True)
class Hand:
    """One detection, in the order and with the label MediaPipe gave it."""

    image: list[Point]  # fractions of the unmirrored camera image
    world: list[Point3D]  # metres
    label: str | None = None  # MediaPipe's "Left" or "Right"; see hands.py
    score: float = 1.0  # confidence in the label


def next_timestamp_ms(now_ms: int, previous_ms: int) -> int:
    """MediaPipe VIDEO mode rejects timestamps that do not increase."""
    return max(now_ms, previous_ms + 1)


class HandDetector:
    def __init__(
        self,
        cv2: Any,
        mp: Any,
        model: Path,
        confidence: float = MIN_CONFIDENCE,
        num_hands: int = 1,
    ) -> None:
        vision = mp.tasks.vision
        options = vision.HandLandmarkerOptions(
            # A buffer avoids MediaPipe's trouble with some Windows file paths.
            base_options=mp.tasks.BaseOptions(model_asset_buffer=model.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=num_hands,
            min_hand_detection_confidence=confidence,
            min_hand_presence_confidence=confidence,
        )
        self._cv2 = cv2
        self._mp = mp
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._timestamp_ms = 0

    def detect(self, frame: Any) -> tuple[list[Hand], float]:
        """Return (hands, inference time in ms)."""
        height, width = frame.shape[:2]
        if width > INFERENCE_WIDTH:  # some cameras ignore the requested size
            frame = self._cv2.resize(
                frame, (INFERENCE_WIDTH, height * INFERENCE_WIDTH // width)
            )
        rgb = self._cv2.cvtColor(frame, self._cv2.COLOR_BGR2RGB)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        self._timestamp_ms = next_timestamp_ms(
            time.monotonic_ns() // 1_000_000, self._timestamp_ms
        )
        start = time.perf_counter()
        result = self._landmarker.detect_for_video(image, self._timestamp_ms)
        elapsed_ms = (time.perf_counter() - start) * 1000
        hands = [
            Hand(
                image=[(p.x, p.y) for p in points],
                world=[(p.x, p.y, p.z) for p in world],
                label=categories[0].category_name,
                score=categories[0].score,
            )
            for points, world, categories in zip(
                result.hand_landmarks, result.hand_world_landmarks, result.handedness
            )
        ]
        return hands, elapsed_ms

    def close(self) -> None:
        self._landmarker.close()
