"""Messages on /ws/tracking. Keep in step with frontend/src/types/tracking.ts."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

PROTOCOL_VERSION: Literal[1] = 1

TrackingState = Literal["off", "starting", "active", "error"]
TrackingError = Literal[
    "camera_unavailable", "camera_lost", "model_missing", "tracking_failed"
]
CameraIndex = Annotated[int, Field(ge=0, le=9)]
ScreenFraction = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class _ServerModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    v: Literal[1] = PROTOCOL_VERSION


class TrackingStatus(_ServerModel):
    type: Literal["tracking.status"] = "tracking.status"
    state: TrackingState
    error: TrackingError | None = None
    camera: CameraIndex | None = None


class HandPointer(_ServerModel):
    """x and y: 0..1 of the screen, origin top-left, already mirrored and smoothed."""

    type: Literal["hand.pointer"] = "hand.pointer"
    visible: bool
    x: ScreenFraction
    y: ScreenFraction
    pinched: bool


class HandClick(_ServerModel):
    """Sent once per pinch."""

    type: Literal["hand.click"] = "hand.click"
    x: ScreenFraction
    y: ScreenFraction


ServerMessage = TrackingStatus | HandPointer | HandClick


class _ClientModel(BaseModel):
    # Strict: "1" or true must not pass as a camera number.
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    v: Literal[1]


class TrackingStart(_ClientModel):
    type: Literal["tracking.start"]
    camera: CameraIndex


class TrackingStop(_ClientModel):
    type: Literal["tracking.stop"]


ClientMessage = Annotated[TrackingStart | TrackingStop, Field(discriminator="type")]
client_message_adapter: TypeAdapter[TrackingStart | TrackingStop] = TypeAdapter(
    ClientMessage
)
