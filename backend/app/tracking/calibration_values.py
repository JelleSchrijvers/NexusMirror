"""The values a calibration sets, per camera.

The defaults are the built-in constants of PointerConfig and hands.py.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from app.schemas.tracking import CalibrationSummary, PinchQuality
from app.tracking.hands import SWAP_LABELS, Side
from app.tracking.pointer import PointerConfig

FORMAT_VERSION = 1
_DEFAULT = PointerConfig()


def _require_numbers(**values: Any) -> None:
    for name, value in values.items():
        # bool is an int in Python, and NaN passes most comparisons.
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(f"{name} must be a finite number, not {value!r}")


@dataclass(frozen=True)
class Zone:
    """The part of the mirrored camera image that is stretched to the screen."""

    left: float = _DEFAULT.zone_left
    right: float = _DEFAULT.zone_right
    top: float = _DEFAULT.zone_top
    bottom: float = _DEFAULT.zone_bottom

    def __post_init__(self) -> None:
        _require_numbers(**asdict(self))
        if not (0 <= self.left < self.right <= 1 and 0 <= self.top < self.bottom <= 1):
            raise ValueError("a zone needs left < right and top < bottom within 0..1")


@dataclass(frozen=True)
class PinchThresholds:
    enter: float = _DEFAULT.pinch_enter
    release: float = _DEFAULT.pinch_release

    def __post_init__(self) -> None:
        _require_numbers(**asdict(self))
        if not 0 < self.enter < self.release:
            raise ValueError("pinch enter must be above 0 and below release")


@dataclass(frozen=True)
class Calibration:
    zone: Zone = field(default_factory=Zone)
    min_cutoff: float = _DEFAULT.min_cutoff
    beta: float = _DEFAULT.beta
    left_pinch: PinchThresholds = field(default_factory=PinchThresholds)
    right_pinch: PinchThresholds = field(default_factory=PinchThresholds)
    # How well open and pinched could be told apart; None: not measured.
    left_quality: PinchQuality | None = None
    right_quality: PinchQuality | None = None
    swap_labels: bool = SWAP_LABELS
    calibrated_at: datetime | None = None  # with a time zone; None: never saved

    def __post_init__(self) -> None:
        if not isinstance(self.zone, Zone):
            raise ValueError("zone must be a Zone")
        for pinch in (self.left_pinch, self.right_pinch):
            if not isinstance(pinch, PinchThresholds):
                raise ValueError("pinch thresholds must be PinchThresholds")
        _require_numbers(min_cutoff=self.min_cutoff, beta=self.beta)
        if self.min_cutoff <= 0 or self.beta < 0:
            raise ValueError("min_cutoff must be above 0 and beta cannot be negative")
        for quality in (self.left_quality, self.right_quality):
            if quality not in (None, "clear", "weak"):
                raise ValueError(f"unknown pinch quality {quality!r}")
        if not isinstance(self.swap_labels, bool):
            raise ValueError("swap_labels must be a bool")
        when = self.calibrated_at
        if when is not None and (
            not isinstance(when, datetime) or when.utcoffset() is None
        ):
            raise ValueError("calibrated_at must be a datetime with a time zone")

    def pointer_config(self, side: Side) -> PointerConfig:
        if side not in ("left", "right"):
            raise ValueError(f"unknown side {side!r}")
        pinch = self.left_pinch if side == "left" else self.right_pinch
        return PointerConfig(
            pinch_enter=pinch.enter,
            pinch_release=pinch.release,
            zone_left=self.zone.left,
            zone_right=self.zone.right,
            zone_top=self.zone.top,
            zone_bottom=self.zone.bottom,
            min_cutoff=self.min_cutoff,
            beta=self.beta,
        )

    def summary(self) -> CalibrationSummary:
        """The values in words, for the screen."""
        default = Zone()
        area = (self.zone.right - self.zone.left) * (self.zone.bottom - self.zone.top)
        relative = area / (
            (default.right - default.left) * (default.bottom - default.top)
        )
        # A lower cutoff smooths a resting hand more strongly.
        cutoff = self.min_cutoff / _DEFAULT.min_cutoff
        return CalibrationSummary(
            reach="small" if relative < 0.75 else "large" if relative > 1.25 else "normal",
            left_pinch=self.left_quality,
            right_pinch=self.right_quality,
            smoothing="strong" if cutoff < 0.8 else "light" if cutoff > 1.25 else "normal",
        )

    def to_dict(self) -> dict[str, Any]:
        """Plain JSON types."""
        data = asdict(self)
        if self.calibrated_at is not None:
            data["calibrated_at"] = self.calibrated_at.isoformat()
        return {"version": FORMAT_VERSION, **data}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Calibration:
        """The reverse of to_dict; ValueError for anything else."""
        try:
            values = dict(data)
            version = values.pop("version")
            if version != FORMAT_VERSION or set(values) != set(cls.__dataclass_fields__):
                raise ValueError("not a calibration of this version")
            values["zone"] = Zone(**values["zone"])
            values["left_pinch"] = PinchThresholds(**values["left_pinch"])
            values["right_pinch"] = PinchThresholds(**values["right_pinch"])
            if values["calibrated_at"] is not None:
                values["calibrated_at"] = datetime.fromisoformat(values["calibrated_at"])
            return cls(**values)
        except (KeyError, TypeError) as error:
            raise ValueError(f"invalid calibration: {error!r}") from None
