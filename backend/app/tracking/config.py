"""Camera tracking settings, read from the environment at startup."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.tracking.detector import MIN_CONFIDENCE

DEFAULT_MODEL = Path(__file__).resolve().parents[2] / "models" / "hand_landmarker.task"
DEFAULT_FPS = 15.0
MAX_FPS = 30.0

MODEL_VARIABLE = "NEXUSMIRROR_MODEL_PATH"
FPS_VARIABLE = "NEXUSMIRROR_TRACKING_FPS"
CONFIDENCE_VARIABLE = "NEXUSMIRROR_DETECTION_CONFIDENCE"


@dataclass(frozen=True)
class CameraConfig:
    model_path: Path = DEFAULT_MODEL
    fps: float = DEFAULT_FPS
    confidence: float = MIN_CONFIDENCE

    def __post_init__(self) -> None:
        # Written as chained comparisons so that NaN is refused too.
        if not 1 <= self.fps <= MAX_FPS:
            raise ValueError(f"{FPS_VARIABLE} must be from 1 to {MAX_FPS:g}")
        if not 0 < self.confidence <= 1:
            raise ValueError(f"{CONFIDENCE_VARIABLE} must be above 0 and at most 1")

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> CameraConfig:
        def number(variable: str, default: float) -> float:
            text = env.get(variable, "").strip()
            if not text:
                return default
            try:
                return float(text)
            except ValueError:
                raise ValueError(f"{variable} must be a number, not {text!r}") from None

        model = env.get(MODEL_VARIABLE, "").strip()
        return cls(
            model_path=Path(model) if model else DEFAULT_MODEL,
            fps=number(FPS_VARIABLE, DEFAULT_FPS),
            confidence=number(CONFIDENCE_VARIABLE, MIN_CONFIDENCE),
        )
