"""Messages on /ws/tracking. Keep in step with frontend/src/types/tracking.ts."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

PROTOCOL_VERSION: Literal[2] = 2

TrackingState = Literal["off", "starting", "active", "error"]
TrackingError = Literal[
    "camera_unavailable", "camera_lost", "model_missing", "tracking_failed"
]
CameraIndex = Annotated[int, Field(ge=0, le=9)]
ScreenFraction = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


Side = Literal["left", "right"]
# Not a Literal: that would let true and 1.0 through even in strict mode.
HandCount = Annotated[int, Field(ge=1, le=2)]
CalibrationStep = Literal["hands", "reach", "pinch", "check"]
CalibrationHint = Literal[
    "show_hands", "hold_still", "open_hand", "too_unclear", "reach_up", "wrong_hand"
]
CalibrationEndReason = Literal["saved", "cancelled", "timeout", "failed"]
CalibrationAction = Literal["start", "redo", "save", "cancel"]
PinchQuality = Literal["clear", "weak"]
Count = Annotated[int, Field(ge=0)]


class _ServerModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    v: Literal[2] = PROTOCOL_VERSION


class TrackingStatus(_ServerModel):
    type: Literal["tracking.status"] = "tracking.status"
    state: TrackingState
    error: TrackingError | None = None
    camera: CameraIndex | None = None


class HandPointer(_ServerModel):
    """x and y: 0..1 of the screen, origin top-left, already mirrored and smoothed."""

    type: Literal["hand.pointer"] = "hand.pointer"
    hand: Side
    visible: bool
    x: ScreenFraction
    y: ScreenFraction
    pinched: bool


class HandClick(_ServerModel):
    """Sent once per pinch."""

    type: Literal["hand.click"] = "hand.click"
    hand: Side
    x: ScreenFraction
    y: ScreenFraction


class ScreenPoint(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    x: ScreenFraction
    y: ScreenFraction


class CalibrationProgress(_ServerModel):
    """Where the calibration is. Only the page that started it gets this."""

    type: Literal["calibration.progress"] = "calibration.progress"
    step: CalibrationStep
    hand: Side | None = None  # the hand being measured, if only one is
    index: Count  # completed items in this step
    total: Count
    progress: ScreenFraction  # of the current item
    target: ScreenPoint | None = None  # the current reach dot
    hint: CalibrationHint | None = None
    left_seen: bool
    right_seen: bool


class CalibrationEnded(_ServerModel):
    type: Literal["calibration.ended"] = "calibration.ended"
    reason: CalibrationEndReason


class CalibrationSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    reach: Literal["small", "normal", "large"]
    left_pinch: PinchQuality | None
    right_pinch: PinchQuality | None
    smoothing: Literal["light", "normal", "strong"]


class CalibrationInfo(_ServerModel):
    """The saved calibration of the running camera, or, when the check step
    starts, the candidate (summary without calibrated_at)."""

    type: Literal["calibration.info"] = "calibration.info"
    calibrated_at: str | None  # ISO 8601 with offset
    summary: CalibrationSummary | None


ServerMessage = (
    TrackingStatus
    | HandPointer
    | HandClick
    | CalibrationProgress
    | CalibrationEnded
    | CalibrationInfo
)


class _ClientModel(BaseModel):
    # Strict: "1" or true must not pass as a camera number.
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    v: Literal[2]


class TrackingStart(_ClientModel):
    type: Literal["tracking.start"]
    camera: CameraIndex
    hands: HandCount


class TrackingStop(_ClientModel):
    type: Literal["tracking.stop"]


class CalibrationCommand(_ClientModel):
    type: Literal[
        "calibration.start",
        "calibration.redo",
        "calibration.save",
        "calibration.cancel",
    ]

    @property
    def action(self) -> CalibrationAction:
        return self.type.removeprefix("calibration.")  # type: ignore[return-value]


ClientMessage = Annotated[
    TrackingStart | TrackingStop | CalibrationCommand, Field(discriminator="type")
]
client_message_adapter: TypeAdapter[
    TrackingStart | TrackingStop | CalibrationCommand
] = TypeAdapter(ClientMessage)
