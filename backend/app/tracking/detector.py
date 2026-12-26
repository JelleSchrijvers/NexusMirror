"""One hand in one camera frame, with MediaPipe's hand landmarker.

Shared by the camera source and tools/measure_tracking.py. OpenCV and MediaPipe
are passed in, so importing this module works without them.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from app.tracking.pointer import Point, Point3D

# Above MediaPipe's 0.5: a cursor that appears without a hand is worse than one
# that appears a moment later.
MIN_CONFIDENCE = 0.7
INFERENCE_WIDTH = 640

# (image points, 3D points in metres)
Hand = tuple[list[Point], list[Point3D]]


def next_timestamp_ms(now_ms: int, previous_ms: int) -> int:
    """MediaPipe VIDEO mode rejects timestamps that do not increase."""
    return max(now_ms, previous_ms + 1)


class HandDetector:
    def __init__(
        self, cv2: Any, mp: Any, model: Path, confidence: float = MIN_CONFIDENCE
    ) -> None:
        vision = mp.tasks.vision
        options = vision.HandLandmarkerOptions(
            # A buffer avoids MediaPipe's trouble with some Windows file paths.
            base_options=mp.tasks.BaseOptions(model_asset_buffer=model.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=confidence,
            min_hand_presence_confidence=confidence,
        )
        self._cv2 = cv2
        self._mp = mp
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._timestamp_ms = 0

    def detect(self, frame: Any) -> tuple[Hand | None, float]:
        """Return (hand or None, inference time in ms)."""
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
        if not result.hand_landmarks:
            return None, elapsed_ms
        points = [(p.x, p.y) for p in result.hand_landmarks[0]]
        world = [(p.x, p.y, p.z) for p in result.hand_world_landmarks[0]]
        return (points, world), elapsed_ms

    def close(self) -> None:
        self._landmarker.close()
