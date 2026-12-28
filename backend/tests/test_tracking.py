import asyncio
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api.tracking import origin_allowed
from app.main import create_app
from app.schemas.tracking import HandClick, HandPointer, TrackingStatus
from app.tracking.factory import SOURCE_VARIABLE, source_factory_from_env
from app.tracking.manager import MAX_PENDING_MESSAGES, TrackingClient, TrackingManager
from app.tracking.simulator import SimStep, SimulatorSource, default_script
from app.tracking.source import Emit, ThreadedTrackingSource

START = {"v": 2, "type": "tracking.start", "camera": 0, "hands": 2}
STOP = {"v": 2, "type": "tracking.stop"}


class FakeSource:
    def __init__(self) -> None:
        self.camera: int | None = None
        self.emit: Emit | None = None
        self.stopped = False
        self.hands: int | None = None
        self.commands: list[str] = []
        self.calibrates = True

    def command(self, action: str) -> bool:
        if self.calibrates:
            self.commands.append(action)
        return self.calibrates

    def start(self, camera: int, hands: int, emit: Emit) -> None:
        self.hands = hands
        self.camera = camera
        self.emit = emit
        emit(TrackingStatus(state="active", camera=camera))

    def stop(self) -> None:
        self.stopped = True


class Sources:
    def __init__(self) -> None:
        self.made: list[FakeSource] = []

    def __call__(self) -> FakeSource:
        self.made.append(FakeSource())
        return self.made[-1]

    def running(self) -> list[FakeSource]:
        return [source for source in self.made if not source.stopped]


def wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 2
    while not condition():
        assert time.monotonic() < deadline, "condition not reached"
        time.sleep(0.005)


@contextmanager
def running_app() -> Iterator[tuple[TestClient, Sources]]:
    sources = Sources()
    with TestClient(create_app(sources)) as client:
        yield client, sources


def state_of(message: dict[str, Any]) -> tuple[str, int | None]:
    assert message["type"] == "tracking.status"
    return message["state"], message["camera"]


def start(socket: Any, camera: int = 0) -> None:
    socket.send_json(START | {"camera": camera})
    assert state_of(socket.receive_json()) == ("starting", camera)
    assert state_of(socket.receive_json()) == ("active", camera)


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "http://localhost",
        "http://localhost:5173",
        "https://127.0.0.1:8000",
        "http://[::1]:4173",
    ],
)
def test_local_origins_are_allowed(origin: str | None) -> None:
    assert origin_allowed(origin)


@pytest.mark.parametrize(
    "origin",
    [
        "",
        "null",
        "http://evil.example",
        "http://localhost.evil.example",
        "http://localhost@evil.example",
        "http://192.168.1.10:5173",
        "file://localhost",
        "ws://localhost",
        "http://[::1",
    ],
)
def test_other_origins_are_refused(origin: str) -> None:
    assert not origin_allowed(origin)


def test_blocked_origin_cannot_connect() -> None:
    with running_app() as (client, sources):
        with pytest.raises(WebSocketDisconnect) as refused:
            with client.websocket_connect(
                "/ws/tracking", headers={"origin": "http://evil.example"}
            ):
                pass
    assert refused.value.code == 1008
    assert sources.made == []


def test_status_arrives_on_connect_and_no_camera_runs() -> None:
    with running_app() as (client, sources):
        with client.websocket_connect(
            "/ws/tracking", headers={"origin": "http://localhost:5173"}
        ) as socket:
            assert socket.receive_json() == {
                "v": 2,
                "type": "tracking.status",
                "state": "off",
                "error": None,
                "camera": None,
            }
    assert sources.made == []


def test_start_stop_and_camera_switch() -> None:
    with running_app() as (client, sources):
        with client.websocket_connect("/ws/tracking") as socket:
            socket.receive_json()
            start(socket, 0)
            socket.send_json(START | {"camera": 2})
            assert state_of(socket.receive_json()) == ("off", None)
            assert state_of(socket.receive_json()) == ("starting", 2)
            assert state_of(socket.receive_json()) == ("active", 2)
            assert [source.camera for source in sources.running()] == [2]
            socket.send_json(STOP)
            assert state_of(socket.receive_json()) == ("off", None)
            assert sources.running() == []


def test_two_clients_share_one_source_and_the_last_one_stops_it() -> None:
    with running_app() as (client, sources):
        with client.websocket_connect("/ws/tracking") as first:
            first.receive_json()
            start(first)
            with client.websocket_connect("/ws/tracking") as second:
                assert state_of(second.receive_json()) == ("active", 0)
                second.send_json(START)
                second.send_json(STOP)
                second.send_json(START)
            assert len(sources.made) == 1
            assert sources.running() == sources.made
        wait_until(lambda: sources.running() == [])


def test_camera_returns_to_the_remaining_client() -> None:
    with running_app() as (client, sources):
        with client.websocket_connect("/ws/tracking") as first:
            first.receive_json()
            start(first, 0)
            with client.websocket_connect("/ws/tracking") as second:
                second.send_json(START | {"camera": 1})
                wait_until(lambda: [s.camera for s in sources.running()] == [1])
            wait_until(lambda: [s.camera for s in sources.running()] == [0])


def test_only_requesting_clients_get_the_hand_and_old_sources_are_ignored() -> None:
    async def scenario() -> None:
        sources = Sources()
        async with TrackingManager(sources) as manager:
            user, watcher = manager.connect(), manager.connect()
            manager.request_start(user, 0)
            await asyncio.sleep(0.1)
            manager.request_start(user, 1)
            await asyncio.sleep(0.1)
            old, new = sources.made
            assert old.emit is not None and new.emit is not None
            old.emit(HandClick(hand="right", x=0.1, y=0.1))
            new.emit(HandClick(hand="right", x=0.9, y=0.9))
            await asyncio.sleep(0.05)
            clicks = [m for m in user._pending if isinstance(m, HandClick)]
            assert [click.x for click in clicks] == [0.9]
            assert not any(isinstance(m, HandClick) for m in watcher._pending)

    asyncio.run(scenario())


def test_bad_messages_are_ignored() -> None:
    bad = [
        "not json",
        "[]",
        "{}",
        '{"v":1,"type":"tracking.start","camera":0,"hands":2}',
        '{"type":"tracking.start","camera":0,"hands":2}',
        '{"v":2,"type":"tracking.start","camera":10,"hands":2}',
        '{"v":2,"type":"tracking.start","camera":"1","hands":2}',
        '{"v":2,"type":"tracking.start","camera":true,"hands":2}',
        '{"v":2,"type":"tracking.start","camera":0,"hands":2,"extra":1}',
        '{"v":2,"type":"tracking.start","camera":0}',
        '{"v":2,"type":"tracking.start","camera":0,"hands":0}',
        '{"v":2,"type":"tracking.start","camera":0,"hands":3}',
        '{"v":2,"type":"tracking.start","camera":0,"hands":true}',
        '{"v":2,"type":"tracking.start","camera":0,"hands":1.0}',
        '{"v":2,"type":"calibration.finish"}',
        '{"v":2,"type":"calibration.start","extra":1}',
        '{"v":2,"type":"hand.click","hand":"left","x":0,"y":0}',
        "[" * 1000,
        " " * 2000,
    ]
    with running_app() as (client, sources):
        with client.websocket_connect("/ws/tracking") as socket:
            socket.receive_json()
            for text in bad:
                socket.send_text(text)
            socket.send_bytes(b"\x00\x01")
            start(socket, 3)
        assert [source.camera for source in sources.made] == [3]


def test_pointer_and_click_reach_the_client() -> None:
    with running_app() as (client, sources):
        with client.websocket_connect("/ws/tracking") as socket:
            socket.receive_json()
            start(socket)
            emit = sources.made[0].emit
            assert emit is not None
            emit(HandClick(hand="right", x=0.25, y=0.75))
            assert socket.receive_json() == {
                "v": 2,
                "type": "hand.click",
                "hand": "right",
                "x": 0.25,
                "y": 0.75,
            }


def test_shutdown_stops_the_source_while_a_client_still_wants_it() -> None:
    # Not through TestClient: it cannot shut down with a socket still open.
    sources = Sources()

    async def scenario() -> None:
        async with TrackingManager(sources) as manager:
            manager.request_start(manager.connect(), 0)
            await asyncio.sleep(0.05)
            assert len(sources.running()) == 1

    asyncio.run(scenario())
    assert sources.running() == []


def pointer(x: float, hand: str = "right") -> HandPointer:
    return HandPointer(hand=hand, visible=True, x=x, y=0.5, pinched=False)


def test_a_slow_client_keeps_only_the_newest_pointer_and_every_click() -> None:
    async def scenario() -> list[object]:
        client = TrackingClient()
        click = HandClick(hand="right", x=0.1, y=0.1)
        status = TrackingStatus(state="active", camera=0)
        for message in (status, pointer(0.1), click, pointer(0.2), pointer(0.3), click):
            client.push(message)
        return [await client.next_message() for _ in range(4)]

    assert asyncio.run(scenario()) == [
        TrackingStatus(state="active", camera=0),
        HandClick(hand="right", x=0.1, y=0.1),
        pointer(0.3),
        HandClick(hand="right", x=0.1, y=0.1),
    ]


def test_a_slow_client_keeps_the_newest_pointer_of_each_hand() -> None:
    async def scenario() -> list[object]:
        client = TrackingClient()
        for message in (pointer(0.1, "left"), pointer(0.2), pointer(0.3, "left")):
            client.push(message)
        client.push(pointer(0.4))
        return [await client.next_message() for _ in range(2)]

    assert asyncio.run(scenario()) == [pointer(0.3, "left"), pointer(0.4)]


def test_a_client_that_never_reads_is_given_up() -> None:
    async def scenario() -> object:
        client = TrackingClient()
        for _ in range(MAX_PENDING_MESSAGES * 3):
            client.push(HandClick(hand="right", x=0, y=0))
        return await client.next_message()

    assert asyncio.run(scenario()) is None


def test_quick_start_stop_start_ends_started_with_one_source() -> None:
    sources = Sources()

    async def scenario() -> None:
        async with TrackingManager(sources) as manager:
            client = manager.connect()
            for camera in (0, 1):
                manager.request_start(client, camera)
                manager.request_stop(client)
                await asyncio.sleep(0)
            manager.request_start(client, 4)
            await asyncio.sleep(0.05)
            assert [source.camera for source in sources.running()] == [4]

    asyncio.run(scenario())
    assert sources.running() == []


def test_asking_again_after_an_error_retries() -> None:
    sources = Sources()

    async def scenario() -> None:
        async with TrackingManager(sources) as manager:
            client = manager.connect()
            manager.request_start(client, 0)
            await asyncio.sleep(0.05)
            emit = sources.made[0].emit
            assert emit is not None
            emit(TrackingStatus(state="error", error="camera_lost", camera=0))
            await asyncio.sleep(0)
            manager.request_start(client, 0)
            await asyncio.sleep(0.05)
            assert len(sources.made) == 2
            assert sources.made[0].stopped

    asyncio.run(scenario())


class Crashing(ThreadedTrackingSource):
    def run(self, camera: int, hands: int, emit: Emit, stopping: object) -> None:
        raise OSError("boom")


def test_a_crashing_source_reports_tracking_failed() -> None:
    seen: list[object] = []
    source = Crashing()
    source.start(1, 2, seen.append)
    wait_until(lambda: bool(seen))
    source.stop()
    source.stop()
    assert seen == [TrackingStatus(state="error", error="tracking_failed", camera=1)]


def test_simulator_emits_one_click_per_pinch_and_hides_a_lost_hand() -> None:
    steps = [
        SimStep(0.1, 0.1),
        SimStep(0.2, 0.2, pinched=True),
        SimStep(0.3, 0.3, pinched=True),
        SimStep(0.3, 0.3, visible=False, pinched=True),
    ]
    seen: list[Any] = []
    source = SimulatorSource({"right": steps}, interval=0.001, repeat=False)
    source.start(0, 2, seen.append)
    wait_until(lambda: len(seen) >= 7)
    source.stop()
    assert [message.type for message in seen] == [
        "tracking.status",
        "calibration.info",
        "hand.pointer",
        "hand.pointer",
        "hand.click",
        "hand.pointer",
        "hand.pointer",
    ]
    assert not seen[-1].visible and not seen[-1].pinched


@pytest.mark.parametrize(("hands", "expected"), [(1, {"right"}), (2, {"left", "right"})])
def test_simulator_sends_the_asked_number_of_hands(
    hands: int, expected: set[str]
) -> None:
    seen: list[Any] = []
    source = SimulatorSource(interval=0.001)
    source.start(0, hands, seen.append)
    wait_until(lambda: len(seen) >= 12)
    source.stop()
    assert {m.hand for m in seen if isinstance(m, HandPointer)} == expected


def test_default_script_is_deterministic_on_screen_and_moves_smoothly() -> None:
    script = default_script()
    assert script == default_script()
    assert all(0 <= step.x <= 1 and 0 <= step.y <= 1 for step in script)
    assert any(step.pinched for step in script)
    assert any(not step.visible for step in script)
    assert max(abs(a.x - b.x) for a, b in zip(script, script[1:])) < 0.03


def test_source_choice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(SOURCE_VARIABLE, "simulator")
    assert isinstance(source_factory_from_env()(), SimulatorSource)
    monkeypatch.setenv(SOURCE_VARIABLE, "webcam")
    with pytest.raises(ValueError):
        source_factory_from_env()


def test_default_source_is_the_camera(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(SOURCE_VARIABLE, raising=False)
    # A missing model ends the run before any camera is touched.
    monkeypatch.setenv("NEXUSMIRROR_MODEL_PATH", "/no/such/model.task")
    with TestClient(create_app()) as client:
        with client.websocket_connect("/ws/tracking") as socket:
            socket.receive_json()
            socket.send_json(START)
            assert socket.receive_json()["state"] == "starting"
            assert socket.receive_json()["error"] == "model_missing"
