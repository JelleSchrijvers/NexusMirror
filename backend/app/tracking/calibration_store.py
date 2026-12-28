"""Where saved calibrations live, one per camera number."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path
from typing import Any, Protocol

from app.tracking.calibration_values import Calibration

logger = logging.getLogger(__name__)

# Outside app/: uvicorn --reload watches that folder.
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "calibration.json"
PATH_VARIABLE = "NEXUSMIRROR_CALIBRATION_PATH"
FILE_VERSION = 1
# Windows refuses to replace a file that a virus scanner or editor holds open.
REPLACE_ATTEMPTS = 3
REPLACE_WAIT_SECONDS = 0.05


def path_from_env(env: Mapping[str, str] = os.environ) -> Path:
    text = env.get(PATH_VARIABLE, "").strip()
    return Path(text) if text else DEFAULT_PATH


class CalibrationStore(Protocol):
    """Called from the tracking thread."""

    def load(self, camera: int) -> Calibration | None: ...

    def save(self, camera: int, calibration: Calibration) -> None: ...


class MemoryCalibrationStore:
    """Forgets everything when the server stops."""

    def __init__(self) -> None:
        self._saved: dict[int, Calibration] = {}

    def load(self, camera: int) -> Calibration | None:
        return self._saved.get(camera)

    def save(self, camera: int, calibration: Calibration) -> None:
        self._saved[camera] = calibration


class _Unusable(Exception):
    """The file exists but is not a calibration file."""


class FileCalibrationStore:
    """One JSON file with an entry per camera. It holds numbers, never images.

    Entries are kept as they are when another camera is saved, also ones this
    version cannot read.
    """

    def __init__(self, path: Path = DEFAULT_PATH) -> None:
        self._path = path
        self._lock = threading.Lock()

    def load(self, camera: int) -> Calibration | None:
        with self._lock:
            try:
                entry = self._read().get(str(camera))
                return None if entry is None else Calibration.from_dict(entry)
            except (OSError, _Unusable, ValueError, OverflowError) as error:
                logger.warning(
                    "Cannot use the calibration of camera %d in %s (%s); "
                    "using the defaults",
                    camera,
                    self._path,
                    error,
                )
                return None

    def save(self, camera: int, calibration: Calibration) -> None:
        """OSError if it was not saved; the old file is then still there."""
        with self._lock:
            try:
                cameras = self._read()
            except _Unusable as error:
                # Kept for the user to look at, not overwritten.
                backup = self._path.with_name(self._path.name + ".bad")
                self._replace(self._path, backup)
                logger.warning("%s (%s); moved to %s", self._path, error, backup)
                cameras = {}
            cameras[str(camera)] = calibration.to_dict()
            self._write({"version": FILE_VERSION, "cameras": cameras})

    def _read(self) -> dict[str, Any]:
        try:
            content = self._path.read_bytes()
        except FileNotFoundError:
            return {}
        try:
            data = json.loads(content.decode("utf-8-sig"))
        except (ValueError, RecursionError) as error:
            raise _Unusable(f"damaged: {error}") from None
        if (
            not isinstance(data, dict)
            or data.get("version") != FILE_VERSION
            or not isinstance(data.get("cameras"), dict)
        ):
            raise _Unusable("not a calibration file of this version")
        return data["cameras"]

    def _write(self, data: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(
            dir=self._path.parent, prefix=self._path.name, suffix=".tmp"
        )
        temporary = Path(name)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                json.dump(data, file, indent=2)
                file.flush()
                os.fsync(file.fileno())
            self._replace(temporary, self._path)
        finally:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)

    def _replace(self, source: Path, target: Path) -> None:
        for attempt in range(1, REPLACE_ATTEMPTS + 1):
            try:
                os.replace(source, target)
                return
            except PermissionError:
                if attempt == REPLACE_ATTEMPTS:
                    raise
                time.sleep(REPLACE_WAIT_SECONDS)
