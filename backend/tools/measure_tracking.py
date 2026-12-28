"""Measure whether MediaPipe hand tracking is fast enough on this computer.

Run from the backend folder:
  .venv\\Scripts\\python tools\\measure_tracking.py --list      (which camera is which)
  .venv\\Scripts\\python tools\\measure_tracking.py --camera 1  (measure with camera 1)

Camera images stay in memory; this script saves and sends nothing.
"""

from __future__ import annotations

import argparse
import math
import os
import platform
import statistics
import sys
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
# Started as a script, sys.path holds tools/ and not the backend folder.
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.tracking.camera import (  # noqa: E402
    FRAME_HEIGHT,
    FRAME_WIDTH,
    CameraError,
    CameraOpenError,
    FrameGrabber,
    open_camera,
)
from app.tracking.config import DEFAULT_MODEL  # noqa: E402
from app.tracking.detector import HandDetector  # noqa: E402

MODEL_URL = (
    "https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full/"
    "resolve/main/hand_landmarker.task"
)

WRIST, THUMB_TIP, INDEX_KNUCKLE, INDEX_TIP, MIDDLE_KNUCKLE = 0, 4, 5, 8, 9
CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),
)  # fmt: skip

# Where the thresholds sit in the gap between "pinched" and "open". Release is
# only halfway, because nobody re-opens as wide as in phase 1 while clicking.
ENTER_FRACTION = 0.25
RELEASE_FRACTION = 0.50
MIN_THRESHOLD_SAMPLES = 10
MIN_PROCESSED_FPS = 10.0
COUNTDOWN_SECONDS = 3
WINDOW_TITLE = "NexusMirror measurement (q or Esc stops)"
CAMERAS_TO_TRY = 5
LIST_SECONDS = 4.0

Point = tuple[float, float]
Point3D = tuple[float, float, float]
# (image points, 3D points in metres) of the one hand this tool measures
Hand = tuple[list[Point], list[Point3D]]


@dataclass(frozen=True)
class Phase:
    key: str
    seconds: float
    instruction: str


PHASES = (
    Phase("open", 8, "Hold an OPEN hand STILL in view, fingers apart."),
    Phase("closed", 8, "TOUCH the tip of your INDEX finger with the tip of your THUMB, and hold."),
    Phase("pinch", 12, "PINCH and RELEASE 5 times, slowly."),
    Phase("away", 4, "Put BOTH hands down, OUT of view."),
)
HAND_PHASES = ("open", "closed", "pinch")


@dataclass
class PhaseData:
    key: str
    wall_s: float = 0.0
    cpu_s: float = 0.0
    camera_frames: int = 0
    processed: int = 0
    hand_frames: int = 0
    inference_ms: list[float] = field(default_factory=list)
    ratios: list[float | None] = field(default_factory=list)  # 3D; None: no hand
    flat_ratios: list[float | None] = field(default_factory=list)  # 2D, to compare
    knuckle: list[Point] = field(default_factory=list)
    tip: list[Point] = field(default_factory=list)


@dataclass
class RunInfo:
    backend: str = "not opened"
    open_s: float | None = None
    resolution: tuple[int, int] | None = None
    target_fps: float = 15.0
    preview: bool = False
    complete: bool = False


class MeasureError(Exception):
    """A problem the user can fix; shown without a traceback."""


class StopRequested(Exception):
    """The user pressed q or Esc in the preview window."""


# --- pure calculations ------------------------------------------------------


def percentile(values: Sequence[float], percent: float) -> float | None:
    """Linearly interpolated percentile, or None without data."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * percent / 100
    low = math.floor(position)
    high = math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def to_pixels(point: Point, width: int, height: int) -> Point:
    return point[0] * width, point[1] * height


def pinch_ratio(landmarks: Sequence[Point], width: int, height: int) -> float | None:
    """Thumb-to-index distance divided by hand size, independent of distance to camera."""

    # x is a fraction of the width and y of the height, so on a non-square image
    # equal normalised steps are different lengths: convert to pixels first.
    def distance(a: int, b: int) -> float:
        return math.dist(
            to_pixels(landmarks[a], width, height),
            to_pixels(landmarks[b], width, height),
        )

    hand_size = distance(WRIST, MIDDLE_KNUCKLE)
    if hand_size == 0:
        return None
    return distance(THUMB_TIP, INDEX_TIP) / hand_size


def pinch_ratio_3d(world: Sequence[Point3D]) -> float | None:
    """The same ratio from MediaPipe's 3D points in metres.

    In the flat image a hand that points towards the camera looks shorter, which
    makes the 2D ratio too large even when the fingers touch.
    """
    hand_size = math.dist(world[WRIST], world[MIDDLE_KNUCKLE])
    if hand_size == 0:
        return None
    return math.dist(world[THUMB_TIP], world[INDEX_TIP]) / hand_size


def shake_px(points: Sequence[Point]) -> float | None:
    """Median movement between two frames; unlike jitter it ignores slow drift."""
    if len(points) < 2:
        return None
    return statistics.median(math.dist(a, b) for a, b in zip(points, points[1:]))


def jitter_px(points: Sequence[Point]) -> float | None:
    """Standard deviation of the 2D position (x and y combined), in pixels."""
    if len(points) < 2:
        return None
    xs, ys = zip(*points)
    return math.sqrt(statistics.pvariance(xs) + statistics.pvariance(ys))


def pinch_thresholds(
    open_ratios: Sequence[float], closed_ratios: Sequence[float]
) -> tuple[float, float] | None:
    """(enter, release), or None if the two poses cannot be told apart."""
    if min(len(open_ratios), len(closed_ratios)) < MIN_THRESHOLD_SAMPLES:
        return None
    closed_high = percentile(closed_ratios, 95)
    open_low = percentile(open_ratios, 5)
    assert closed_high is not None and open_low is not None
    gap = open_low - closed_high
    if gap <= 0:
        return None
    return closed_high + gap * ENTER_FRACTION, closed_high + gap * RELEASE_FRACTION


def count_pinches(ratios: Iterable[float | None], enter: float, release: float) -> int:
    """Count pinches with hysteresis; frames without a hand keep the state."""
    pinched = False
    count = 0
    for ratio in ratios:
        if ratio is None:
            continue
        if not pinched and ratio < enter:
            pinched = True
            count += 1
        elif pinched and ratio > release:
            pinched = False
    return count


def fmt(value: float | None, digits: int = 1) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def hand_seen(phases: Sequence[PhaseData]) -> bool:
    return any(p.hand_frames for p in phases if p.key in HAND_PHASES)


def spread(ratios: Sequence[float | None]) -> str:
    values = [r for r in ratios if r is not None]
    p5, median, p95 = (percentile(values, p) for p in (5, 50, 95))
    return f"{fmt(p5, 2)} / {fmt(median, 2)} / {fmt(p95, 2)} (n={len(values)})"


def timing_lines(phases: Sequence[PhaseData], info: RunInfo, cores: int) -> list[str]:
    wall = sum(p.wall_s for p in phases)
    inference = [ms for p in phases for ms in p.inference_ms]
    camera_fps = sum(p.camera_frames for p in phases) / wall if wall else None
    processed_fps = sum(p.processed for p in phases) / wall if wall else None
    cpu_core = sum(p.cpu_s for p in phases) / wall * 100 if wall else None
    cpu_machine = None if cpu_core is None else cpu_core / cores
    average = statistics.fmean(inference) if inference else None
    if processed_fps is None or not inference:
        verdict = "NOT MEASURED"
    else:
        passed = processed_fps >= MIN_PROCESSED_FPS
        verdict = "OK, at least" if passed else "TOO SLOW, below"
        verdict += f" {MIN_PROCESSED_FPS:.0f} processed frames per second"
        if not info.complete:
            verdict += " (partial run)"
    if camera_fps is not None and camera_fps < MIN_PROCESSED_FPS:
        verdict += " (the camera itself is this slow: try more light)"
    return [
        f"camera fps: {fmt(camera_fps)}",
        f"processed fps: {fmt(processed_fps)} (target {info.target_fps:g})",
        f"inference ms: average {fmt(average)}, p95 {fmt(percentile(inference, 95))}",
        f"process CPU: {fmt(cpu_core)}% of one core, {fmt(cpu_machine)}% of the machine",
        f"VERDICT: {verdict}",
    ]


def hand_lines(phases: Sequence[PhaseData]) -> list[str]:
    data = {p.key: p for p in phases}
    empty = PhaseData("none")
    opened, closed, pinch, away = (
        data.get(key, empty) for key in ("open", "closed", "pinch", "away")
    )

    def share(phase: PhaseData) -> str:
        if not phase.processed:
            return "n/a"
        percent = phase.hand_frames / phase.processed * 100
        return f"{percent:.0f}% ({phase.hand_frames}/{phase.processed})"

    thresholds = pinch_thresholds(
        [r for r in opened.ratios if r is not None],
        [r for r in closed.ratios if r is not None],
    )
    if thresholds is None:
        threshold_text = "none (too few hand frames, or open and pinched overlap)"
        counted = "n/a"
    else:
        enter, release = thresholds
        threshold_text = (
            f"enter < {enter:.2f}, release > {release:.2f} "
            f"({ENTER_FRACTION:.0%} and {RELEASE_FRACTION:.0%} of the way "
            "from pinched p95 to open p5)"
        )
        counted = (
            str(count_pinches(pinch.ratios, enter, release))
            if pinch.processed
            else "n/a"
        )
    return [
        f"hand found: open {share(opened)}, pinched {share(closed)}, "
        f"pinching {share(pinch)}",
        f"false detections without hand: {share(away)}",
        f"3D pinch ratio open   p5/median/p95: {spread(opened.ratios)}",
        f"3D pinch ratio closed p5/median/p95: {spread(closed.ratios)}",
        f"2D pinch ratio open   p5/median/p95: {spread(opened.flat_ratios)}",
        f"2D pinch ratio closed p5/median/p95: {spread(closed.flat_ratios)}",
        f"jitter open hand: knuckle(5) {fmt(jitter_px(opened.knuckle))} px, "
        f"tip(8) {fmt(jitter_px(opened.tip))} px",
        f"shake per frame: knuckle(5) {fmt(shake_px(opened.knuckle))} px, "
        f"tip(8) {fmt(shake_px(opened.tip))} px",
        f"thresholds: {threshold_text}",
        f"pinches counted: {counted} (you were asked for 5)",
    ]


def format_block(
    phases: Sequence[PhaseData],
    info: RunInfo,
    versions: dict[str, str],
    cpu_name: str,
    cores: int,
) -> str:
    size = "n/a" if info.resolution is None else "{}x{}".format(*info.resolution)
    lines = [
        "=== NEXUSMIRROR MEASUREMENT ===",
        ", ".join(f"{name} {version}" for name, version in versions.items()),
        f"CPU: {cpu_name or 'unknown'} ({cores} logical cores)",
        f"camera: {info.backend}, opened in {fmt(info.open_s)} s, {size}",
        f"preview window: {'on' if info.preview else 'off'}, "
        f"run complete: {'yes' if info.complete else 'no'}",
        *timing_lines(phases, info, cores),
        *hand_lines(phases),
        "=== END ===",
    ]
    return "\n".join(lines)


# --- camera and window ------------------------------------------------------


def open_camera_or_explain(
    cv2: Any, index: int, width: int, height: int
) -> tuple[Any, Any, str]:
    try:
        return open_camera(cv2, index, width, height)
    except CameraOpenError as error:
        raise MeasureError(
            f"{error}\n"
            "- Close other apps that use the camera (Teams, Zoom, Camera app, browser).\n"
            "- Windows Settings > Privacy & security > Camera: allow camera access,\n"
            "  also for desktop apps.\n"
            "- Another camera? Run with --list to see which number is which."
        ) from None


def show_on_top(cv2: Any, view: Any) -> None:
    cv2.imshow(WINDOW_TITLE, view)
    # Otherwise Windows may open the window behind the terminal, unseen.
    cv2.setWindowProperty(WINDOW_TITLE, cv2.WND_PROP_TOPMOST, 1)


def show_preview(
    cv2: Any,
    frame: Any,
    hand: Hand | None,
    caption: str,
) -> None:
    height, width = frame.shape[:2]
    view = cv2.flip(frame, 1)  # mirrored, like looking in a mirror
    if hand is not None:
        landmarks, world = hand
        points = [(int((1 - x) * width), int(y * height)) for x, y in landmarks]
        for a, b in CONNECTIONS:
            cv2.line(view, points[a], points[b], (0, 255, 0), 2)
        for point in points:
            cv2.circle(view, point, 4, (0, 0, 255), -1)
        caption += f"  pinch {fmt(pinch_ratio_3d(world), 2)}"
    cv2.putText(
        view, caption, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2
    )
    show_on_top(cv2, view)
    if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
        raise StopRequested


# --- choosing a camera ------------------------------------------------------


def show_camera(cv2: Any, capture: Any, frame: Any, index: int) -> None:
    """Show one camera for a few seconds with its number in large letters."""
    end = time.perf_counter() + LIST_SECONDS
    while time.perf_counter() < end:
        ok, newer = capture.read()
        view = cv2.flip(newer if ok else frame, 1)
        for color, thickness in (((0, 0, 0), 14), ((255, 255, 255), 4)):
            cv2.putText(
                view,
                f"CAMERA {index}",
                (30, 90),
                cv2.FONT_HERSHEY_SIMPLEX,
                2.4,
                color,
                thickness,
            )
        show_on_top(cv2, view)
        if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
            raise StopRequested


def list_cameras(args: argparse.Namespace) -> int:
    """Show every camera OpenCV can open, with the number to pass to --camera."""
    cv2 = import_cv2()
    found: list[int] = []
    print(f"Trying cameras 0 to {CAMERAS_TO_TRY - 1}. Each one is shown briefly.")
    try:
        for index in range(CAMERAS_TO_TRY):
            try:
                capture, frame, backend = open_camera_or_explain(
                    cv2, index, args.width, args.height
                )
            except MeasureError as error:
                print(f"  camera {index}: {str(error).splitlines()[0]}", flush=True)
                continue
            found.append(index)
            height, width = frame.shape[:2]
            dark = ", picture is black: covered or not a real camera?"
            print(
                f"  camera {index}: works ({backend}, {width}x{height}"
                f"{dark if frame.mean() < 5 else ''})",
                flush=True,
            )
            try:
                show_camera(cv2, capture, frame, index)
            finally:
                capture.release()
    finally:
        cv2.destroyAllWindows()
    if not found:
        raise MeasureError(
            "No camera works. Close other apps that use it, and check Windows\n"
            "Settings > Privacy & security > Camera."
        )
    print("\nUse the number of the camera you want, for example:")
    print(
        "  .venv\\Scripts\\python tools\\measure_tracking.py "
        f"--camera {found[-1]} --preview"
    )
    return 0


# --- measuring --------------------------------------------------------------


def import_cv2() -> Any:
    try:
        import cv2
    except ImportError as error:
        raise MeasureError(
            f"OpenCV is missing or broken: {error}\n"
            "Run: .venv\\Scripts\\python -m pip install -r requirements.txt"
        ) from None
    return cv2


def countdown(cv2: Any, grabber: FrameGrabber, preview: bool) -> None:
    for remaining in range(COUNTDOWN_SECONDS, 0, -1):
        print(f"  starting in {remaining}...", flush=True)
        end = time.perf_counter() + 1
        while time.perf_counter() < end:
            item = grabber.wait_newer(grabber.count)
            if preview and item is not None:
                show_preview(cv2, item[1], None, f"get ready {remaining}")


def measure_phase(
    cv2: Any,
    grabber: FrameGrabber,
    detector: HandDetector,
    phase: Phase,
    data: PhaseData,
    info: RunInfo,
) -> None:
    """Fill `data` in place so that an interrupted phase still counts."""
    interval = 1 / info.target_fps
    seen = grabber.count
    first_frame = grabber.count
    cpu_start = time.process_time()
    start = due = time.perf_counter()
    end = start + phase.seconds
    try:
        while (now := time.perf_counter()) < end:
            if now < due:
                time.sleep(min(due, end) - now)
                continue
            item = grabber.wait_newer(seen)
            if item is None:
                continue
            seen, frame = item
            height, width = frame.shape[:2]
            hands, elapsed_ms = detector.detect(frame)
            hand = (hands[0].image, hands[0].world) if hands else None
            record(data, hand, elapsed_ms, width, height)
            if info.preview:
                show_preview(cv2, frame, hand, phase.key)
            # Never try to catch up on missed slots.
            due = max(due + interval, time.perf_counter())
    finally:
        # A stalled camera must not count as slow processing.
        stopped = min(time.perf_counter(), grabber.last_time + interval)
        data.wall_s = max(stopped - start, 0.0)
        data.cpu_s = time.process_time() - cpu_start
        data.camera_frames = grabber.count - first_frame


def record(
    data: PhaseData,
    hand: Hand | None,
    elapsed_ms: float,
    width: int,
    height: int,
) -> None:
    data.processed += 1
    data.inference_ms.append(elapsed_ms)
    if hand is None:
        data.ratios.append(None)
        data.flat_ratios.append(None)
        return
    landmarks, world = hand
    data.hand_frames += 1
    data.ratios.append(pinch_ratio_3d(world))
    data.flat_ratios.append(pinch_ratio(landmarks, width, height))
    data.knuckle.append(to_pixels(landmarks[INDEX_KNUCKLE], width, height))
    data.tip.append(to_pixels(landmarks[INDEX_TIP], width, height))


def measure(args: argparse.Namespace, info: RunInfo, results: list[PhaseData]) -> None:
    print(
        "Loading OpenCV and MediaPipe (can take a while). "
        "Technical warnings from MediaPipe are normal.",
        flush=True,
    )
    try:
        import cv2
        import mediapipe as mp
    except ImportError as error:
        raise MeasureError(
            f"A library is missing or broken: {error}\n"
            "Run: .venv\\Scripts\\python -m pip install -r requirements.txt"
        ) from None
    try:
        detector = HandDetector(cv2, mp, args.model)
    except Exception as error:  # MediaPipe raises several unrelated types
        raise MeasureError(
            f"MediaPipe could not load {args.model}: {error}\n"
            "Delete the file and download it again."
        ) from None

    grabber = None
    try:
        print(f"Opening camera {args.camera}...", flush=True)
        started = time.perf_counter()
        capture, frame, info.backend = open_camera_or_explain(
            cv2, args.camera, args.width, args.height
        )
        info.open_s = time.perf_counter() - started
        info.resolution = (frame.shape[1], frame.shape[0])
        grabber = FrameGrabber(lambda _cancelled: capture)
        print(f"Camera open ({info.backend}, {info.open_s:.1f} s).")
        detector.detect(frame)  # warm-up: the first call is unusually slow

        for number, phase in enumerate(PHASES, start=1):
            print(
                f"\nPhase {number} of {len(PHASES)} ({phase.seconds:g} s): "
                f"{phase.instruction}",
                flush=True,
            )
            countdown(cv2, grabber, info.preview)
            print("  GO", flush=True)
            results.append(PhaseData(phase.key))
            measure_phase(cv2, grabber, detector, phase, results[-1], info)
            print("  done", flush=True)
        info.complete = True
    finally:
        if grabber is not None:
            grabber.close()
        detector.close()
        if info.preview:
            cv2.destroyAllWindows()


# --- command line -----------------------------------------------------------


def positive(text: str) -> float:
    value = float(text)
    if not (value > 0 and math.isfinite(value)):
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Measure hand tracking speed.")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--width", type=int, default=FRAME_WIDTH)
    parser.add_argument("--height", type=int, default=FRAME_HEIGHT)
    parser.add_argument(
        "--fps", type=positive, default=15, help="target processing rate"
    )
    parser.add_argument("--preview", action="store_true", help="show the camera")
    parser.add_argument(
        "--list", action="store_true", help="show every camera with its number"
    )
    return parser.parse_args(argv)


def check_model(model: Path) -> None:
    if model.is_file():
        return
    raise MeasureError(
        f"Model file not found: {model}\n"
        "Download it from the backend folder with:\n"
        "  if not exist models mkdir models\n"
        f"  curl -L -o models\\hand_landmarker.task {MODEL_URL}"
    )


def library_version(*packages: str) -> str:
    for package in packages:
        try:
            return metadata.version(package)
        except metadata.PackageNotFoundError:
            continue
    return "unknown"


def sends_usage_statistics(version: str) -> bool:
    """MediaPipe builds from 0.10.35 on contain Google's usage uploader."""
    parts = version.split(".")
    if len(parts) < 3 or not all(part.isdigit() for part in parts[:3]):
        return True  # unknown version: warn rather than promise something
    return tuple(int(part) for part in parts[:3]) >= (0, 10, 34)


def warn_about_usage_statistics() -> None:
    version = library_version("mediapipe")
    if sends_usage_statistics(version):
        print(
            f"Note: MediaPipe {version} itself may send usage statistics to Google "
            "(no images).\n"
            "The version in requirements.txt does not contain that uploader."
        )


def report(info: RunInfo, results: Sequence[PhaseData]) -> None:
    versions = {
        "Python": platform.python_version(),
        "mediapipe": library_version("mediapipe"),
        "OpenCV": library_version("opencv-contrib-python", "opencv-python"),
    }
    print()
    print(
        format_block(results, info, versions, platform.processor(), os.cpu_count() or 1)
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    info = RunInfo(target_fps=args.fps, preview=args.preview)
    results: list[PhaseData] = []
    print(
        "Privacy: camera images stay in memory. This script saves and sends "
        "no images."
    )
    warn_about_usage_statistics()
    status = 0
    if not (args.preview or args.list):
        print("No window opens without --preview: follow the text in this terminal.")
    try:
        if args.list:
            return list_cameras(args)
        check_model(args.model)
        measure(args, info, results)
    except (MeasureError, CameraError) as error:
        print(f"\nERROR: {error}", file=sys.stderr)
        status = 1
    except (KeyboardInterrupt, StopRequested):
        print("\nStopped by you.")
        status = 130

    if not any(p.processed for p in results):
        if status == 130:
            print("Nothing was measured yet.")
        return status
    report(info, results)
    if status == 0 and not hand_seen(results):
        print(
            "\nERROR: no hand was ever detected, so only the timings are useful.\n"
            "Use more light, show your whole hand, and check with --preview.",
            file=sys.stderr,
        )
        status = 2
    return status


if __name__ == "__main__":
    sys.exit(main())
