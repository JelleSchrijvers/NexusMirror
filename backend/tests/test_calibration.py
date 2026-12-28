import asyncio
import json
import math
import random
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

import pytest
from test_camera_source import FakeDetector, Run, make_hand
from test_tracking import Sources, wait_until

from app.schemas.tracking import (
    CalibrationEnded,
    CalibrationInfo,
    CalibrationProgress,
    HandClick,
    HandPointer,
    ServerMessage,
    TrackingStatus,
    client_message_adapter,
)
from app.tracking.calibration import (
    REACH_TARGETS,
    _thresholds,
    create_session,
    fit_zone,
)
from app.tracking.calibration_runner import CalibrationRunner, load_session
from app.tracking.calibration_store import (
    DEFAULT_PATH,
    FileCalibrationStore,
    MemoryCalibrationStore,
    path_from_env,
)
from app.tracking.calibration_values import Calibration, PinchThresholds, Zone
from app.tracking.detector import Hand
from app.tracking.hands import SIDES, HandAssigner, Side
from app.tracking.manager import TrackingManager
from app.tracking.pointer import HandPointerTracker, PointerConfig, PointerOutput
from app.tracking.simulator import SimulatedCalibrationSession, SimulatorSource

CHANGED = Calibration(
    zone=Zone(0.3, 0.7, 0.2, 0.6),
    min_cutoff=0.8,
    beta=2,
    left_pinch=PinchThresholds(0.5, 0.6),
    left_quality="weak",
    swap_labels=False,
)


def progress(step: str = "reach", index: int = 0, value: float = 0) -> CalibrationProgress:
    return CalibrationProgress(
        step=step,
        index=index,
        total=4,
        progress=value,
        left_seen=True,
        right_seen=True,
    )


class FakeSession:
    """Measures until check() is called."""

    def __init__(self) -> None:
        self.candidate: Calibration | None = None
        self.check = threading.Event()
        self.seen: list[set[str]] = []
        self.redone = 0

    def update(self, now: float, hands: Mapping) -> list:
        self.seen.append(set(hands))
        if self.check.is_set():
            self.candidate = CHANGED
            return [progress("check")]
        return [progress("pinch")]

    def redo(self) -> list:
        self.redone += 1
        self.check.clear()
        self.candidate = None
        return []


def test_default_values_are_the_built_in_constants() -> None:
    assert Calibration().pointer_config("left") == PointerConfig()
    assert Calibration().pointer_config("right") == PointerConfig()
    assert Calibration().swap_labels is True


def test_each_side_gets_its_own_pinch_thresholds() -> None:
    left, right = CHANGED.pointer_config("left"), CHANGED.pointer_config("right")
    assert (left.pinch_enter, left.pinch_release) == (0.5, 0.6)
    assert right.pinch_enter == PointerConfig().pinch_enter
    assert left.zone_left == right.zone_left == 0.3 and left.beta == 2


def test_values_survive_the_round_trip_through_json() -> None:
    saved = replace(CHANGED, calibrated_at=datetime(2026, 12, 27, 9, tzinfo=timezone.utc))
    for value in (Calibration(), saved):
        assert Calibration.from_dict(json.loads(json.dumps(value.to_dict()))) == value


@pytest.mark.parametrize(
    "change",
    [
        {"min_cutoff": float("nan")},
        {"min_cutoff": 0},
        {"beta": True},
        {"swap_labels": 1},
        {"left_quality": "great"},
        {"calibrated_at": datetime(2026, 1, 1)},
        {"zone": {"left": 0.8, "right": 0.2, "top": 0, "bottom": 1}},
    ],
)
def test_invalid_values_are_refused(change: dict) -> None:
    with pytest.raises(ValueError):
        replace(Calibration(), **change)


@pytest.mark.parametrize(
    "change",
    [
        {"version": 2},
        {"extra": 1},
        {"zone": None},
        {"left_pinch": {"enter": "0.5", "release": 1}},
        {"calibrated_at": "yesterday"},
    ],
)
def test_from_dict_refuses_other_data(change: dict) -> None:
    with pytest.raises(ValueError):
        Calibration.from_dict(Calibration().to_dict() | change)
    with pytest.raises(ValueError):
        Calibration.from_dict({})


def test_summary_puts_the_values_in_words() -> None:
    assert Calibration().summary().model_dump() == {
        "reach": "normal",
        "left_pinch": None,
        "right_pinch": None,
        "smoothing": "normal",
    }
    words = CHANGED.summary()
    assert (words.reach, words.left_pinch, words.smoothing) == ("small", "weak", "strong")


@pytest.mark.parametrize("name", ["start", "redo", "save", "cancel"])
def test_client_commands(name: str) -> None:
    text = json.dumps({"v": 2, "type": f"calibration.{name}"})
    assert client_message_adapter.validate_json(text).action == name


def test_placeholder_session_ends_as_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    # None in sys.modules makes the import fail, whether or not the module exists.
    error = ModuleNotFoundError(name="app.tracking.calibration")

    def missing(name, *args, **kwargs):
        if name == "app.tracking.calibration":
            raise error
        return real(name, *args, **kwargs)

    real = __import__
    monkeypatch.setattr("builtins.__import__", missing)
    session = load_session(Calibration(), 2)
    assert session.update(0, {}) == [CalibrationEnded(reason="failed")]


def runner_with(session, store=None) -> tuple[CalibrationRunner, list[ServerMessage]]:
    sent: list[ServerMessage] = []
    runner = CalibrationRunner(
        1, 2, sent.append, store or MemoryCalibrationStore(), lambda _b, _h: session
    )
    return runner, sent


def test_progress_is_sent_on_change_and_at_most_15_times_a_second() -> None:
    values = iter([0.1, 0.1, 0.2, 0.3, 0.3])

    class Stepping(FakeSession):
        def update(self, now, hands):
            return [progress(value=next(values))]

    runner, sent = runner_with(Stepping())
    runner.command("start")
    for now in (0, 0.1, 0.2, 0.21, 0.3):
        runner.frame(now, {})
    # 0.3 arrived too soon at 0.21 and went out on the next frame.
    assert [m.progress for m in sent] == [0.1, 0.2, 0.3]


def test_save_stores_the_candidate_with_a_date_per_camera() -> None:
    store, session = MemoryCalibrationStore(), FakeSession()
    runner, sent = runner_with(session, store)
    runner.command("start")
    runner.command("save")  # nothing to save yet
    assert runner.measuring and store.load(1) is None
    session.check.set()
    runner.frame(0, {})
    assert not runner.measuring and runner.values == CHANGED
    info = sent[0]
    assert info.calibrated_at is None and info.summary == CHANGED.summary()
    runner.command("save")
    saved = store.load(1)
    assert saved is not None and saved.calibrated_at is not None
    assert replace(saved, calibrated_at=None) == CHANGED
    assert store.load(0) is None
    assert sent[-2] == CalibrationInfo(
        calibrated_at=saved.calibrated_at.isoformat(), summary=CHANGED.summary()
    )
    assert sent[-1] == CalibrationEnded(reason="saved")


@pytest.mark.parametrize("action", ["cancel", "redo"])
def test_leaving_the_check_step_restores_the_saved_values(action: str) -> None:
    session = FakeSession()
    runner, sent = runner_with(session)
    runner.command("start")
    session.check.set()
    runner.frame(0, {})
    runner.command(action)
    assert runner.values == Calibration()
    assert sent[-1] == CalibrationInfo(calibrated_at=None, summary=None)
    assert runner.measuring == (action == "redo")


class BrokenStore(MemoryCalibrationStore):
    def load(self, camera):
        raise OSError("no disk")

    def save(self, camera, calibration):
        raise OSError("no disk")


def test_errors_end_the_run_and_never_raise() -> None:
    session = FakeSession()
    session.check.set()
    runner, sent = runner_with(session, BrokenStore())
    runner.command("start")
    runner.frame(0, {})
    runner.command("save")
    assert sent[-1] == CalibrationEnded(reason="failed")
    assert runner.values == Calibration()

    def crash(_now, _hands):
        raise RuntimeError("bug")

    session.update = crash
    runner.command("start")
    runner.frame(1, {})
    assert sent[-1] == CalibrationEnded(reason="failed") and not runner.measuring


def test_no_pointer_or_click_while_measuring_then_the_candidate_runs(
    tmp_path: Path,
) -> None:
    session = FakeSession()
    detector = FakeDetector([make_hand(False, label="Left")])
    run = Run(tmp_path, detector=detector, session_factory=lambda _b, _h: session)

    def pointers() -> list[HandPointer]:
        return [m for m in run.messages if isinstance(m, HandPointer)]

    run.wait(lambda: bool(pointers()) and pointers()[-1].visible)
    assert pointers()[-1].hand == "right"
    run.source.command("start")
    run.wait(lambda: not pointers()[-1].visible)
    quiet = len(run.messages)
    detector.script = [make_hand(True, label="Left")]  # pinching while measuring
    calls = detector.calls
    run.wait(lambda: detector.calls > calls + 8)
    assert not any(
        isinstance(m, (HandPointer, HandClick)) for m in run.messages[quiet:]
    )
    assert session.seen[-1] == {"right"}
    detector.script = [make_hand(False, label="Left")]
    session.check.set()
    # CHANGED does not swap labels, so the same hand is now the left one.
    run.wait(lambda: pointers()[-1].visible and pointers()[-1].hand == "left")
    detector.script = [make_hand(True, label="Left")]
    run.wait(lambda: any(isinstance(m, HandClick) for m in run.messages[quiet:]))
    run.source.stop()


def test_only_the_owner_calibrates_and_leaving_cancels() -> None:
    sources = Sources()

    async def settle() -> None:
        await asyncio.sleep(0.05)

    def got(client, kind) -> list:
        found = [m for m in client._pending if isinstance(m, kind)]
        client._pending.clear()
        return found

    async def scenario() -> None:
        async with TrackingManager(sources) as manager:
            owner, other, idle = (manager.connect() for _ in range(3))
            manager.calibration(owner, "start")  # nothing runs yet
            assert got(owner, CalibrationEnded)[0].reason == "failed"
            manager.request_start(owner, 0)
            manager.request_start(other, 0)
            await settle()
            manager.calibration(idle, "start")  # did not ask for tracking
            assert got(idle, CalibrationEnded)[0].reason == "failed"
            source = sources.made[0]
            manager.calibration(owner, "start")
            manager.calibration(other, "start")
            assert got(other, CalibrationEnded)[0].reason == "failed"
            manager.calibration(other, "save")
            manager.calibration(other, "redo")
            assert source.commands == ["start"]

            source.emit(progress())
            source.emit(progress(value=0.5))
            info = CalibrationInfo(calibrated_at=None, summary=None)
            source.emit(info)
            await settle()
            assert got(owner, CalibrationProgress) == [progress(value=0.5)]
            assert got(other, CalibrationInfo) == [info]
            assert got(idle, CalibrationProgress) == []
            assert info in manager.connect()._pending

            manager.disconnect(owner)
            assert source.commands == ["start", "cancel"]
            manager.calibration(other, "start")
            assert source.commands[-1] == "start"
            # A newer wish restarts the source, which ends the run.
            manager.request_start(idle, 3, 1)
            await settle()
            assert [m.reason for m in got(other, CalibrationEnded)] == ["cancelled"]
            assert (sources.made[1].camera, sources.made[1].hands) == (3, 1)

            manager.calibration(idle, "start")
            sources.made[1].emit(
                TrackingStatus(state="error", error="camera_lost", camera=3)
            )
            await settle()
            assert [m.reason for m in got(idle, CalibrationEnded)] == ["failed"]

    asyncio.run(scenario())


def test_a_source_without_calibration_answers_failed() -> None:
    sources = Sources()

    async def scenario() -> None:
        async with TrackingManager(sources) as manager:
            client = manager.connect()
            manager.request_start(client, 0)
            await asyncio.sleep(0.05)
            sources.made[0].calibrates = False
            manager.calibration(client, "start")
            assert client._pending[-1] == CalibrationEnded(reason="failed")

    asyncio.run(scenario())


def test_changing_the_hand_count_restarts_the_source() -> None:
    sources = Sources()

    async def scenario() -> None:
        async with TrackingManager(sources) as manager:
            client = manager.connect()
            for hands in (2, 1, 1):
                manager.request_start(client, 0, hands)
                await asyncio.sleep(0.05)
            assert [source.hands for source in sources.made] == [2, 1]

    asyncio.run(scenario())


@pytest.mark.parametrize("hands", [1, 2])
def test_simulated_session_walks_through_every_step(hands: int) -> None:
    session = SimulatedCalibrationSession(Calibration(), hands, item_seconds=1)
    steps = []
    for i in range(400):
        event = session.update(i / 10, {})[0]
        if not steps or steps[-1] != (event.step, event.hand, event.index):
            steps.append((event.step, event.hand, event.index))
        if event.step == "reach":
            assert event.target is not None
        assert (session.candidate is not None) == (event.step == "check")
    assert [s for s, _, _ in steps].count("pinch") == 3 * hands
    assert steps[-1][0] == "check"
    session.redo()
    assert session.candidate is None


def test_simulator_calibrates_and_remembers_the_result() -> None:
    store = MemoryCalibrationStore()
    seen: list[ServerMessage] = []

    def of(kind) -> list:
        return [m for m in seen if isinstance(m, kind)]

    source = SimulatorSource(
        interval=0.002, calibration_store=store, calibration_item_seconds=0.01
    )
    source.start(2, 2, seen.append)
    assert source.command("start")
    wait_until(lambda: any(m.step == "check" for m in of(CalibrationProgress)))
    source.command("save")
    wait_until(lambda: bool(of(CalibrationEnded)))
    source.stop()
    assert of(CalibrationEnded)[0].reason == "saved"
    assert store.load(2) is not None


# --- create_session: a synthetic user runs the whole calibration -------------
#
# Positions are camera fractions (unmirrored). The user's right hand is on the image's
# left when the hands are uncrossed. The user's own mirror zone is _TRUE_ZONE.

_TRUE_ZONE = Zone(left=0.2, right=0.8, top=0.15, bottom=0.7)
_TRUE_BOUNDS = (0.2, 0.8, 0.15, 0.7)  # left, right, top, bottom of _TRUE_ZONE


def _bounds(zone: Zone) -> tuple[float, float, float, float]:
    return zone.left, zone.right, zone.top, zone.bottom
# The pointing hand (left) rests higher than the other, so it is the highest at every dot.
_REST = {"left": (0.7, 0.5), "right": (0.3, 0.9)}
_CYCLE = 1.6  # one pinch: open, close, hold closed, reopen
# Just over the 2 s the hands step needs, so the user moves on before the reach starts.
_HOLD_SECONDS = 2.6

State = dict[str, tuple[tuple[float, float], float]]  # side -> (position, pinch ratio)
Pose = Callable[[float], State]
Segment = tuple[float, Pose]


@dataclass(frozen=True)
class _User:
    zone: Zone = _TRUE_ZONE
    closed: float = 0.35
    pinch_open: float = 1.0  # open ratio between pinches; the hands step uses 1.0
    labels_correct: bool = True  # False: MediaPipe labels the user's hands the other way
    noise: float = 0.002


def _image_of(zone: Zone, sx: float, sy: float) -> tuple[float, float]:
    """Camera position of a screen spot: the inverse of pointer.to_screen."""
    x = 1 - zone.left - (zone.right - zone.left) * sx
    y = zone.top + (zone.bottom - zone.top) * sy
    return x, y


def _pinch_ratio(t: float, open_ratio: float, closed: float) -> float:
    phase = t % _CYCLE
    if phase < 0.5:
        return open_ratio
    if phase < 0.7:
        return open_ratio + (closed - open_ratio) * (phase - 0.5) / 0.2
    if phase < 1.1:
        return closed
    if phase < 1.3:
        return closed + (open_ratio - closed) * (phase - 1.1) / 0.2
    return open_ratio


def _raw_hand(
    user: _User, side: Side, pos: tuple[float, float], ratio: float, rng: random.Random
) -> Hand:
    x, y = (c + rng.gauss(0.0, user.noise) for c in pos)
    image = [(x, y)] * 21
    image[0] = (x, y + 0.05)  # the wrist sits below the knuckle
    world = [(0.0, 0.0, 0.0)] * 21
    world[9] = (0.0, 0.0, 1.0)  # hand size: wrist to middle knuckle is 1
    world[8] = (rng.gauss(ratio, 0.01), 0.0, 0.0)  # index tip: the ratio is what we set
    right_label = "Left" if user.labels_correct else "Right"  # SWAP_LABELS assumes this
    label = right_label if side == "right" else ("Right" if user.labels_correct else "Left")
    return Hand(image, world, label, 0.9)


def _frames(
    segments: Sequence[Segment], rng: random.Random, fps: float = 15.0, dropout: float = 0.03
) -> list[tuple[float, State]]:
    """Irregular frame times, and some frames where a hand is missing."""
    t, frames = 0.0, []
    for seconds, pose in segments:
        local = 0.0
        while local < seconds:
            state = {s: v for s, v in pose(local).items() if rng.random() >= dropout}
            frames.append((t, state))
            step = rng.uniform(0.75, 1.25) / fps
            t += step
            local += step
    return frames


def _hold(seconds: float, state: State) -> Segment:
    return seconds, lambda _: state


def _glide(
    side: Side,
    start: tuple[float, float],
    end: tuple[float, float],
    seconds: float,
    others: State,
) -> Segment:
    def pose(t: float) -> State:
        share = min(1.0, t / seconds)
        pos = (start[0] + (end[0] - start[0]) * share, start[1] + (end[1] - start[1]) * share)
        return {side: (pos, 1.0), **others}

    return seconds, pose


def _pinching(side: Side, user: _User, cycles: int, others: State) -> Segment:
    rest = _REST[side]

    def pose(t: float) -> State:
        return {side: (rest, _pinch_ratio(t, user.pinch_open, user.closed)), **others}

    return cycles * _CYCLE, pose


def _rest_except(sides: Sequence[Side], side: Side) -> State:
    return {s: (_REST[s], 1.0) for s in sides if s != side}


def _timeline(user: _User, hands: int, cycles: int = 6) -> list[Segment]:
    """Hold still, point at the four dots, then pinch each hand `cycles` times."""
    sides: tuple[Side, ...] = ("right", "left") if hands == 2 else ("left",)
    segments: list[Segment] = [_hold(_HOLD_SECONDS, {s: (_REST[s], 1.0) for s in sides})]
    position = _REST["left"]
    others = _rest_except(sides, "left")
    for sx, sy in REACH_TARGETS:
        target = _image_of(user.zone, sx, sy)
        segments.append(_glide("left", position, target, 0.6, others))
        segments.append(_hold(1.6, {"left": (target, 1.0), **others}))
        position = target
    segments.append(_glide("left", position, _REST["left"], 0.6, others))
    segments.append(_pinching("left", user, cycles, others))
    if hands == 2:
        segments.append(_pinching("right", user, cycles, _rest_except(sides, "right")))
    return segments


def _drive(
    user: _User,
    segments: Sequence[Segment],
    rng: random.Random,
    *,
    hands: int = 2,
    base: Calibration | None = None,
    fps: float = 15.0,
) -> tuple[object, list[tuple[float, object]]]:
    """Feeds the frames through the same assigner the camera uses; stops at the candidate."""
    base = base or Calibration()
    session = create_session(base, hands)
    assigner = HandAssigner(base.swap_labels)
    timed: list[tuple[float, object]] = []
    for t, state in _frames(segments, rng, fps):
        raw = [_raw_hand(user, side, pos, ratio, rng) for side, (pos, ratio) in state.items()]
        timed += [(t, event) for event in session.update(t, assigner.assign(t, raw))]
        if session.candidate is not None:
            break
    return session, timed


def _progress_of(timed: Sequence[tuple[float, object]]) -> list[CalibrationProgress]:
    return [e for _, e in timed if isinstance(e, CalibrationProgress)]


def _play(
    candidate: Calibration, user: _User, rng: random.Random, segments: Sequence[Segment], fps: float
) -> dict[str, list[PointerOutput]]:
    """Runs the candidate's pointer trackers, as the camera source does after the check."""
    assigner = HandAssigner(candidate.swap_labels)
    trackers: dict[Side, HandPointerTracker] = {}
    outputs: dict[str, list[PointerOutput]] = {"left": [], "right": []}
    for t, state in _frames(segments, rng, fps, dropout=0.0):
        raw = {side: _raw_hand(user, side, pos, ratio, rng) for side, (pos, ratio) in state.items()}
        keys = assigner.assign(t, list(raw.values()))
        for side, hand in raw.items():
            key = next(k for k, assigned in keys.items() if assigned is hand)
            tracker = trackers.get(key) or HandPointerTracker(candidate.pointer_config(key))
            trackers[key] = tracker
            outputs[side].append(tracker.update(t, hand.image, hand.world))
    return outputs


def _check_candidate_works(
    candidate: Calibration, user: _User, rng: random.Random, hands: int, fps: float
) -> None:
    sides: tuple[Side, ...] = ("right", "left") if hands == 2 else ("left",)
    for sx, sy in REACH_TARGETS:
        target = _image_of(user.zone, sx, sy)
        segments = [_hold(1.5, {"left": (target, 1.0), **_rest_except(sides, "left")})]
        last = _play(candidate, user, rng, segments, fps)["left"][-1]
        assert last.visible
        assert abs(last.x - sx) < 0.05 and abs(last.y - sy) < 0.05, (sx, sy, last)
    for side in sides:
        rest = _rest_except(sides, side)
        pinch = [_hold(0.5, rest), _pinching(side, user, 5, rest)]
        clicks = _play(candidate, user, rng, pinch, fps)
        assert sum(o.clicked is not None for o in clicks[side]) == 5, side
        for other in sides:
            if other != side:
                assert sum(o.clicked is not None for o in clicks[other]) == 0


@pytest.mark.parametrize("hands", [1, 2])
def test_a_full_run_finds_the_reach_and_the_pinches(hands: int) -> None:
    user = _User()
    session, timed = _drive(user, _timeline(user, hands), random.Random(hands), hands=hands)
    candidate = session.candidate
    assert candidate is not None
    assert candidate.calibrated_at is None
    assert candidate.swap_labels is True
    zone = candidate.zone
    for got, want in zip(_bounds(zone), _TRUE_BOUNDS, strict=True):
        assert got == pytest.approx(want, abs=0.03)
    assert candidate.left_quality == "clear"
    assert candidate.right_quality == ("clear" if hands == 2 else None)
    assert 0.5 <= candidate.min_cutoff <= 2.0
    last = _progress_of(timed)[-1]
    assert (last.step, last.index, last.total) == ("check", 0, 8)


@pytest.mark.parametrize("closed", [0.35, 0.72])
@pytest.mark.parametrize("fps", [5.0, 15.0, 30.0])
def test_two_hands_point_and_click_with_the_candidate(closed: float, fps: float) -> None:
    user = _User(closed=closed)
    rng = random.Random(int(closed * 100) + int(fps))
    session, _ = _drive(user, _timeline(user, 2), rng, hands=2, fps=fps)
    assert session.candidate is not None
    _check_candidate_works(session.candidate, user, rng, hands=2, fps=fps)


@pytest.mark.parametrize("closed", [0.35, 0.72])
def test_one_hand_points_and_clicks_with_the_candidate(closed: float) -> None:
    user = _User(closed=closed)
    rng = random.Random(9)
    session, _ = _drive(user, _timeline(user, 1), rng, hands=1)
    assert session.candidate is not None
    _check_candidate_works(session.candidate, user, rng, hands=1, fps=15.0)


def test_swapped_labels_are_detected_and_the_pointers_still_work() -> None:
    user = _User(labels_correct=False)
    rng = random.Random(21)
    session, _ = _drive(user, _timeline(user, 2), rng, hands=2)
    candidate = session.candidate
    assert candidate is not None
    assert candidate.swap_labels is False
    _check_candidate_works(candidate, user, rng, hands=2, fps=15.0)


def test_one_pose_cannot_fill_several_dots() -> None:
    user = _User()
    target = _image_of(user.zone, *REACH_TARGETS[0])
    rest_right = _rest_except(SIDES, "left")
    segments = [
        _hold(_HOLD_SECONDS, {s: (_REST[s], 1.0) for s in SIDES}),
        _glide("left", _REST["left"], target, 0.6, rest_right),
        _hold(8.0, {"left": (target, 1.0), **rest_right}),
    ]
    session, timed = _drive(user, segments, random.Random(7), hands=2)
    assert session.candidate is None
    reach = [p.index for p in _progress_of(timed) if p.step == "reach"]
    assert max(reach) == 1


def test_a_closed_hand_does_not_pass_the_first_step() -> None:
    user = _User()
    closed = {"left": ((0.7, 0.5), 0.3), "right": ((0.3, 0.5), 0.3)}
    session, timed = _drive(user, [_hold(10.0, closed)], random.Random(3), hands=2)
    assert session.candidate is None
    last = _progress_of(timed)[-1]
    assert (last.step, last.index, last.progress, last.hint) == ("hands", 0, 0.0, "open_hand")


def test_a_hand_missing_for_a_short_moment_keeps_the_hold() -> None:
    user = _User()
    both = {s: (_REST[s], 1.0) for s in SIDES}
    short, long = [_hold(1.0, both), _hold(0.2, {}), _hold(1.4, both)], [
        _hold(1.0, both),
        _hold(0.5, {}),
        _hold(1.4, both),
    ]
    short_session, _ = _drive(user, short, random.Random(1), hands=2)
    long_session, long_timed = _drive(user, long, random.Random(1), hands=2)
    # The 0.2 s gap is ignored; the 0.5 s gap restarts the hold, which ends after the run.
    assert short_session.candidate is None
    assert _progress_of(long_timed)[-1].step == "hands"


def test_a_small_gap_gives_weak_pinch_values() -> None:
    user = _User(closed=0.7)
    session, _ = _drive(user, _timeline(user, 2), random.Random(11), hands=2)
    candidate = session.candidate
    assert candidate is not None
    assert candidate.left_quality == "weak" and candidate.right_quality == "weak"
    assert candidate.left_pinch.enter == pytest.approx(0.835, abs=0.02)
    assert candidate.left_pinch.release - candidate.left_pinch.enter >= 0.06


def test_an_unclear_pinch_is_repeated_once_then_the_base_values_are_kept() -> None:
    user = _User(closed=0.72, pinch_open=0.9)
    session, timed = _drive(user, _timeline(user, 2, cycles=16), random.Random(4), hands=2)
    candidate = session.candidate
    assert candidate is not None
    assert candidate.left_pinch == PinchThresholds()
    assert candidate.right_pinch == PinchThresholds()
    assert candidate.left_quality == "weak"
    assert any(p.hint == "too_unclear" for p in _progress_of(timed))


def test_a_reach_that_is_too_small_restarts_with_a_hint() -> None:
    user = _User(zone=Zone(left=0.4, right=0.52, top=0.2, bottom=0.7))
    session, timed = _drive(user, _timeline(user, 2)[:9], random.Random(6), hands=2)
    assert session.candidate is None
    unclear = [p for p in _progress_of(timed) if p.hint == "too_unclear"]
    assert unclear and all(p.step == "reach" and p.index == 0 for p in unclear)


def test_no_progress_for_a_minute_ends_the_run() -> None:
    user = _User()
    closed = {"left": ((0.7, 0.5), 0.3), "right": ((0.3, 0.5), 0.3)}
    session, timed = _drive(user, [_hold(70.0, closed)], random.Random(2), hands=2)
    ended = [t for t, e in timed if isinstance(e, CalibrationEnded)]
    assert len(ended) == 1 and 59.0 <= ended[0] <= 61.0
    assert timed[-1][1] == CalibrationEnded(reason="timeout")
    assert session.update(ended[0] + 1, {}) == []


def test_redo_starts_again_from_the_first_step() -> None:
    user = _User()
    session, _ = _drive(user, _timeline(user, 2), random.Random(5), hands=2)
    assert session.candidate is not None
    assert session.redo() == []
    assert session.candidate is None
    (event,) = session.update(0.0, {})
    assert (event.step, event.index) == ("hands", 0)


def test_fit_zone_recovers_the_zone_from_the_four_dots() -> None:
    dots = [_image_of(_TRUE_ZONE, sx, sy) for sx, sy in REACH_TARGETS]
    zone = fit_zone(dots)
    assert zone is not None
    for got, want in zip(_bounds(zone), _TRUE_BOUNDS, strict=True):
        assert got == pytest.approx(want, abs=1e-9)
    assert fit_zone(list(reversed(dots))) is None


@pytest.mark.parametrize("seed", range(20))
def test_random_input_never_crashes(seed: int) -> None:
    rng = random.Random(seed)
    session = create_session(Calibration(), rng.choice([1, 2]))
    t = 0.0
    for _ in range(1500):
        t += rng.uniform(0.02, 0.12)
        present: dict[Side, Hand] = {}
        for side in SIDES:
            if rng.random() < 0.7:
                image = [(rng.random(), rng.random()) for _ in range(21)]
                if rng.random() < 0.05:
                    image[5] = (math.nan, 0.5)
                world = [(0.0, 0.0, 0.0)] * 21
                world[9] = (0.0, 0.0, 1.0)
                world[8] = (rng.uniform(0.0, 1.5), 0.0, 0.0)
                present[side] = Hand(image, world, "Left", 0.5)
        session.update(t, present)
        if session.candidate is not None:
            assert 0.0 <= session.candidate.zone.left < session.candidate.zone.right <= 1.0
            break


# --- which hand fills the dots ----------------------------------------------

_HOME = {"left": (0.66, 0.5), "right": (0.34, 0.5)}  # both held level in step 1
_LOW = {"left": (0.72, 0.9), "right": (0.28, 0.9)}  # resting, below the dots


def _reach_segments(
    pointers: Sequence[Side], resting: dict[Side, tuple[float, float]]
) -> list[Segment]:
    """Step 1 with both hands, then `pointers[i]` points at dot i while the other
    hand is (or goes to) `resting`. A hand that stops pointing goes there too."""
    segments: list[Segment] = [_hold(_HOLD_SECONDS, {s: (_HOME[s], 1.0) for s in SIDES})]
    at = dict(_HOME)
    for side, (sx, sy) in zip(pointers, REACH_TARGETS, strict=True):
        other: Side = "right" if side == "left" else "left"
        target = _image_of(_TRUE_ZONE, sx, sy)
        if at[other] != resting[other]:
            moving = {side: (at[side], 1.0)}
            segments.append(_glide(other, at[other], resting[other], 0.6, moving))
            at[other] = resting[other]
        others = {other: (at[other], 1.0)}
        segments.append(_glide(side, at[side], target, 0.6, others))
        segments.append(_hold(1.8, {side: (target, 1.0), **others}))
        at[side] = target
    return segments


@pytest.mark.parametrize("resting", [_HOME, _LOW], ids=["held up", "low"])
@pytest.mark.parametrize(
    "pointers",
    [
        ("left",) * 4,
        ("right",) * 4,
        ("left", "left", "right", "right"),
        ("right", "left", "right", "left"),
    ],
    ids=["left", "right", "switch once", "alternate"],
)
def test_whichever_hand_points_fills_the_dots(
    pointers: tuple[Side, ...], resting: dict[Side, tuple[float, float]]
) -> None:
    user = _User()
    segments = _reach_segments(pointers, resting)
    session, timed = _drive(user, segments, random.Random(13), hands=2)
    progress_ = _progress_of(timed)
    assert progress_[-1].step == "pinch", progress_[-1]
    assert not any(p.hint == "too_unclear" for p in progress_)
    zone = session._zone  # type: ignore[attr-defined]
    for got, want in zip(_bounds(zone), _TRUE_BOUNDS, strict=True):
        assert got == pytest.approx(want, abs=0.03)


@pytest.mark.parametrize("low", ["left", "right"])
def test_a_hand_lowered_to_rest_does_not_fill_the_first_dot(low: Side) -> None:
    user = _User()
    other: Side = "right" if low == "left" else "left"
    held = {other: (_HOME[other], 1.0)}
    segments = [
        _hold(_HOLD_SECONDS, {s: (_HOME[s], 1.0) for s in SIDES}),
        _glide(low, _HOME[low], _LOW[low], 0.6, held),
        _hold(6.0, {low: (_LOW[low], 1.0), **held}),
        # The raised hand leaves the picture: the low one must still not count.
        _hold(4.0, {low: (_LOW[low], 1.0)}),
    ]
    _, timed = _drive(user, segments, random.Random(14), hands=2)
    last = _progress_of(timed)[-1]
    assert (last.step, last.index, last.progress) == ("reach", 0, 0.0)


def test_holding_still_next_to_the_last_dot_restarts_with_a_hint() -> None:
    user = _User()
    first = _image_of(user.zone, *REACH_TARGETS[0])
    near = (first[0] - 0.05, first[1])  # all the reach this user has
    held = {"right": (_HOME["right"], 1.0)}
    segments = [
        _hold(_HOLD_SECONDS, {s: (_HOME[s], 1.0) for s in SIDES}),
        _glide("left", _HOME["left"], first, 0.6, held),
        _hold(1.3, {"left": (first, 1.0), **held}),
        _glide("left", first, near, 0.3, held),
        _hold(5.0, {"left": (near, 1.0), **held}),
    ]
    _, timed = _drive(user, segments, random.Random(15), hands=2)
    reach = [(t, p) for t, p in timed if p.step == "reach"]
    filled = next(t for t, p in reach if p.index == 1)
    unclear = next(t for t, p in reach if p.hint == "too_unclear")
    assert 4.0 <= unclear - filled <= 5.0
    assert next(p for t, p in reach if t == unclear).index == 0


def test_a_reach_that_never_fits_times_out() -> None:
    user = _User(zone=Zone(left=0.4, right=0.52, top=0.2, bottom=0.7))
    attempt = _timeline(user, 2)[1:9]  # four glides and holds
    segments = _timeline(user, 2)[:1] + attempt * 12
    _, timed = _drive(user, segments, random.Random(16), hands=2)
    assert timed[-1][1] == CalibrationEnded(reason="timeout")


# --- what counts as an open hand ---------------------------------------------


def _shaped_hand(ratio: float, curled: bool) -> Hand:
    """A right hand with real finger joints: stretched, or curled into the palm."""
    world = [(0.0, 0.0, 0.0)] * 21
    world[9] = (0.0, 0.09, 0.0)
    for x, (tip, joint) in zip((-0.02, 0.0, 0.02, 0.04), ((8, 6), (12, 10), (16, 14), (20, 18))):
        world[joint] = (x, 0.13, 0.0)
        world[tip] = (x, 0.07, 0.03) if curled else (x, 0.17, 0.0)
    thumb = world[8]
    world[4] = (thumb[0] - ratio * 0.09, thumb[1], thumb[2])
    return Hand([(0.5, 0.5)] * 21, world, "Left", 0.9)


@pytest.mark.parametrize(
    ("ratio", "curled", "passes"),
    [
        (0.7, False, True),  # relaxed open hand with the thumb near the index
        (0.55, False, True),
        (0.3, False, False),  # pinching with the other fingers stretched
        (0.7, True, False),  # a fist with the thumb held out
        (0.3, True, False),  # a closed fist
        (1.1, True, True),  # the pinch ratio alone is still enough
    ],
)
def test_the_first_step_needs_an_open_hand(ratio: float, curled: bool, passes: bool) -> None:
    session = create_session(Calibration(), 1)
    hand = _shaped_hand(ratio, curled)
    for frame in range(40):
        (event,) = session.update(frame / 15, {"right": hand})
    assert (event.step == "reach") is passes
    assert passes or event.hint == "open_hand"


@pytest.mark.parametrize("fps", [5.0, 30.0])
def test_the_still_hand_is_measured_over_time_not_frames(fps: float) -> None:
    # Slow drift: 0.06 a second. Over half a second the centre lags 0.015, under
    # the 0.04 limit at any frame rate.
    session = create_session(Calibration(), 1)
    for frame in range(int(fps * 2.5)):
        hand = _shaped_hand(1.0, curled=False)
        drifted = replace(hand, image=[(0.3 + 0.06 * frame / fps, 0.5)] * 21)
        (event,) = session.update(frame / fps, {"right": drifted})
    assert event.step == "reach"


# --- the calibration file ----------------------------------------------------

_SAVED = replace(CHANGED, calibrated_at=datetime(2026, 12, 27, 9, tzinfo=timezone.utc))


def test_each_camera_keeps_its_own_values_across_restarts(tmp_path: Path) -> None:
    path = tmp_path / "data" / "calibration.json"
    store = FileCalibrationStore(path)
    assert store.load(0) is None and not path.exists()
    store.save(0, _SAVED)
    store.save(1, Calibration())
    again = FileCalibrationStore(path)
    assert again.load(0) == _SAVED and again.load(1) == Calibration()
    assert again.load(2) is None
    assert json.loads(path.read_text())["version"] == 1
    assert [p.name for p in path.parent.iterdir()] == ["calibration.json"]


@pytest.mark.parametrize(
    "content",
    [b"", b"{not json", b"\xff\xfe\x00", b"[1]", b'{"version": 9, "cameras": {}}', b"[" * 100_000],
    ids=["empty", "broken", "binary", "list", "newer", "deep"],
)
def test_a_damaged_file_warns_and_is_kept_aside(
    tmp_path: Path, content: bytes, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "calibration.json"
    path.write_bytes(content)
    store = FileCalibrationStore(path)
    assert store.load(0) is None and "using the defaults" in caplog.text
    store.save(0, _SAVED)
    assert store.load(0) == _SAVED
    assert (tmp_path / "calibration.json.bad").read_bytes() == content


@pytest.mark.parametrize(
    "entry",
    ['"x"', "{}", '{"version": 1, "beta": ' + "9" * 400 + "}"],
    ids=["string", "empty", "huge"],
)
def test_one_bad_entry_does_not_touch_the_others(tmp_path: Path, entry: str) -> None:
    path = tmp_path / "calibration.json"
    good = json.dumps(_SAVED.to_dict())
    path.write_text(f'{{"version": 1, "cameras": {{"0": {good}, "1": {entry}}}}}')
    store = FileCalibrationStore(path)
    assert store.load(1) is None and store.load(0) == _SAVED
    store.save(2, Calibration())
    cameras = json.loads(path.read_text())["cameras"]
    assert cameras["1"] == json.loads(entry) and store.load(0) == _SAVED


def test_a_failed_write_keeps_the_old_file_and_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "calibration.json"
    store = FileCalibrationStore(path)
    store.save(1, _SAVED)
    before = path.read_bytes()

    def refuse(_source, _target) -> None:
        raise PermissionError("in use")

    monkeypatch.setattr("app.tracking.calibration_store.os.replace", refuse)
    session = FakeSession()
    session.check.set()
    runner, sent = runner_with(session, store)
    assert runner.values == _SAVED
    runner.command("start")
    runner.frame(0, {})
    runner.command("save")
    assert sent[-1] == CalibrationEnded(reason="failed")
    assert runner.values == _SAVED
    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["calibration.json"]


def test_the_path_can_be_set_and_is_outside_the_watched_code() -> None:
    assert path_from_env({}) == DEFAULT_PATH
    assert path_from_env({"NEXUSMIRROR_CALIBRATION_PATH": " x/c.json "}) == Path("x/c.json")
    backend = Path(__file__).resolve().parents[1]
    assert DEFAULT_PATH == backend / "data" / "calibration.json"


def test_the_camera_source_loads_the_file_on_every_start(tmp_path: Path) -> None:
    store = FileCalibrationStore(tmp_path / "calibration.json")

    def announced() -> CalibrationInfo:
        run = Run(tmp_path, calibration_store=store)
        run.wait(lambda: any(isinstance(m, CalibrationInfo) for m in run.messages))
        run.source.stop()
        return next(m for m in run.messages if isinstance(m, CalibrationInfo))

    assert announced().calibrated_at is None
    store.save(0, _SAVED)
    assert announced().calibrated_at == _SAVED.calibrated_at.isoformat()


def test_only_the_calibrating_page_gets_the_hand_meanwhile() -> None:
    sources = Sources()
    click = HandClick(hand="left", x=0.5, y=0.5)
    shown = HandPointer(hand="left", visible=True, x=0.5, y=0.5, pinched=False)
    hidden = HandPointer(hand="left", visible=False, x=0, y=0, pinched=False)

    def hand_messages(client) -> list:
        found = [m for m in client._pending if isinstance(m, (HandClick, HandPointer))]
        client._pending.clear()
        return found

    async def scenario() -> None:
        async with TrackingManager(sources) as manager:
            owner, other = manager.connect(), manager.connect()
            manager.request_start(owner, 0)
            manager.request_start(other, 0)
            await asyncio.sleep(0.05)
            manager.calibration(owner, "start")
            for message in (hidden, shown, click):
                sources.made[0].emit(message)
                await asyncio.sleep(0.01)
                assert hand_messages(owner) == [message]
                assert hand_messages(other) == ([hidden] if message is hidden else [])
            manager.calibration(owner, "cancel")
            sources.made[0].emit(click)
            await asyncio.sleep(0.01)
            assert hand_messages(other) == [click]

    asyncio.run(scenario())


# --- pauses, mistakes and limits ----------------------------------------------


def _both(y: float = 0.5, apart: float = 0.0) -> State:
    """Both hands held open: at `y`, each `apart` further out than in step 1."""
    return {
        "left": ((_HOME["left"][0] + apart, y), 1.0),
        "right": ((_HOME["right"][0] - apart, y), 1.0),
    }


@pytest.mark.parametrize(
    "pause",
    [_both(y=0.6), _both(y=0.64), _both(apart=0.1), _both(y=0.47)],
    ids=["lowered", "lowered far", "apart", "a little higher"],
)
def test_a_pause_is_not_taken_for_the_first_dot(pause: State) -> None:
    segments = [_hold(_HOLD_SECONDS, _both()), _hold(8.0, pause)]
    _, timed = _drive(_User(), segments, random.Random(17))
    reach = [(t, p) for t, p in timed if p.step == "reach"]
    assert all(p.index == 0 for _, p in reach)
    hinted = next(t for t, p in reach if p.hint == "reach_up")
    assert hinted - reach[0][0] <= 5.0


def test_a_wrong_first_dot_is_dropped_and_the_reach_can_be_done_again() -> None:
    user = _User()
    wrong = (0.6, 0.35)  # raised, but not the dot: dot 2 cannot follow from here
    right: State = {"right": (_HOME["right"], 1.0)}
    segments = [
        _hold(_HOLD_SECONDS, _both()),
        _glide("left", _HOME["left"], wrong, 0.4, right),
        _hold(1.4, {"left": (wrong, 1.0), **right}),
        _hold(7.0, _both()),
    ]
    _, timed = _drive(user, segments + _timeline(user, 2)[1:9], random.Random(18))
    hints = [p.hint for p in _progress_of(timed)]
    assert "too_unclear" in hints
    assert _progress_of(timed)[-1].step == "pinch"


def test_false_detections_cannot_keep_the_check_step_open() -> None:
    user = _User()
    watching = _hold(200.0, {"left": (_REST["left"], 1.0)})
    session = create_session(Calibration(), 2)
    assigner = HandAssigner(True)
    started = None
    rng = random.Random(19)
    for t, state in _frames(_timeline(user, 2) + [watching], rng):
        raw = [_raw_hand(user, s, pos, r, rng) for s, (pos, r) in state.items()]
        (event,) = session.update(t, assigner.assign(t, raw))
        if started is None and session.candidate is not None:
            started = t
        if event == CalibrationEnded(reason="timeout"):
            break
    assert started is not None
    assert 180.0 < t - started < 181.0


class _Pinching:
    """A session taken through steps 1 and 2; then fed one ratio per hand."""

    def __init__(self, open_ratio: float = 1.0, user: _User = _User()) -> None:
        self.user, self.rng, self.t = user, random.Random(20), 0.0
        self.session = create_session(Calibration(), 2)
        self.assigner = HandAssigner(True)
        self.last: CalibrationProgress
        self.hold(_HOLD_SECONDS, open_ratio, open_ratio)
        at = _HOME["left"]
        for sx, sy in REACH_TARGETS:
            target = _image_of(user.zone, sx, sy)
            self._run(0.6, lambda t, a=at, b=target: (
                a[0] + (b[0] - a[0]) * t / 0.6, a[1] + (b[1] - a[1]) * t / 0.6
            ), open_ratio, open_ratio)
            self._run(1.3, lambda t, b=target: b, open_ratio, open_ratio, until="pinch")
            at = target
        assert self.last.step == "pinch"

    def _run(
        self, seconds, left_at, left: float, right: float, until: str = ""
    ) -> None:
        start = self.t
        while self.t - start < seconds:
            raw = [
                _raw_hand(self.user, "left", left_at(self.t - start), left, self.rng),
                _raw_hand(self.user, "right", _HOME["right"], right, self.rng),
            ]
            (self.last,) = self.session.update(self.t, self.assigner.assign(self.t, raw))
            self.t += 1 / 15
            if self.last.step == until:
                return

    def hold(self, seconds: float, left: float, right: float) -> None:
        self._run(seconds, lambda _: _HOME["left"], left, right)

    def pinch(self, side: str, times: int, closed: float, opened: float) -> None:
        for _ in range(times):
            for ratio in (closed, opened):
                self.hold(0.3, *((ratio, opened) if side == "left" else (opened, ratio)))


def test_a_hand_spread_wider_in_step_1_can_still_pinch() -> None:
    run = _Pinching(open_ratio=1.4)
    run.pinch("left", 12, 0.3, 1.0)  # quick pinching, never held open for long
    run.pinch("right", 1, 0.3, 1.0)
    assert (run.last.hand, run.last.index) == ("right", 1)


def test_step_3_first_needs_the_hand_open() -> None:
    run = _Pinching()
    run.hold(1.0, 0.3, 1.0)  # already pinched: letting go is not a pinch
    assert run.last.hint == "open_hand"
    run.hold(0.5, 1.0, 1.0)
    assert (run.last.hint, run.last.index) == (None, 0)


def test_pinching_the_other_hand_gets_a_hint_until_the_asked_one_pinches() -> None:
    run = _Pinching()
    run.hold(0.5, 1.0, 1.0)
    run.pinch("right", 1, 0.3, 1.0)
    assert run.last.hint is None
    run.pinch("right", 1, 0.3, 1.0)
    assert (run.last.hint, run.last.hand, run.last.index) == ("wrong_hand", "left", 0)
    run.pinch("left", 1, 0.3, 1.0)
    assert (run.last.hint, run.last.index) == (None, 1)


def test_a_pinch_is_entered_above_the_deepest_one_recorded() -> None:
    pinch = _thresholds(0.3, 1.0, [0.3, 0.3, 0.7])
    assert pinch.enter == pytest.approx(0.72)
    assert pinch.release == pytest.approx(0.79)


def test_a_candidate_that_swaps_the_labels_applies_on_its_own_frame(
    tmp_path: Path,
) -> None:
    session = FakeSession()  # its candidate does not swap the labels, the base does
    detector = FakeDetector([make_hand(False, label="Left")])
    run = Run(tmp_path, detector=detector, session_factory=lambda _b, _h: session)
    update = session.update

    def update_then_mislabel(now, hands):
        events = update(now, hands)
        # From the frame after the candidate arrived, the detector's label is wrong.
        # The new values must already have placed the hand by then.
        if session.candidate is not None:
            detector.script = [make_hand(False, label="Right")]
        return events

    session.update = update_then_mislabel

    def shown() -> list[str]:
        return [
            m.hand for m in run.messages if isinstance(m, HandPointer) and m.visible
        ]

    run.wait(lambda: bool(shown()))
    run.source.command("start")
    run.wait(lambda: bool(session.seen))
    before = len(shown())
    session.check.set()
    run.wait(lambda: len(shown()) > before + 3)
    assert set(shown()[before:]) == {"left"}
    run.source.stop()
