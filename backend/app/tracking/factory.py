"""Chooses the tracking source from NEXUSMIRROR_TRACKING_SOURCE."""

import os
from functools import partial

from app.tracking.calibration_store import (
    FileCalibrationStore,
    MemoryCalibrationStore,
    path_from_env,
)
from app.tracking.camera_source import CameraSource
from app.tracking.config import CameraConfig
from app.tracking.simulator import SimulatorSource
from app.tracking.source import SourceFactory

SOURCE_VARIABLE = "NEXUSMIRROR_TRACKING_SOURCE"


def source_factory_from_env() -> SourceFactory:
    name = os.environ.get(SOURCE_VARIABLE, "").strip().lower() or "camera"
    if name == "simulator":
        # In memory, so that a simulated run never overwrites real measurements.
        # One store for all runs, so it survives a restart of the source.
        return partial(SimulatorSource, calibration_store=MemoryCalibrationStore())
    if name == "camera":
        # Read now, so that a wrong value stops the server instead of the camera.
        return partial(
            CameraSource,
            CameraConfig.from_env(),
            calibration_store=FileCalibrationStore(path_from_env()),
        )
    raise ValueError(f"{SOURCE_VARIABLE} must be camera or simulator, not {name!r}")
