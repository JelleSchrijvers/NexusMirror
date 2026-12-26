"""Shares one tracking source between any number of WebSocket clients.

Everything here runs on the event loop; only source.start/stop go to a thread.
"""

import asyncio
import logging
from collections import deque

from app.schemas.tracking import HandPointer, ServerMessage, TrackingStatus
from app.tracking.source import SourceFactory, TrackingSource

logger = logging.getLogger(__name__)

# Only a client that stopped reading gets this far behind.
MAX_PENDING_MESSAGES = 64


class TrackingClient:
    """The messages waiting for one connection."""

    def __init__(self) -> None:
        self._pending: deque[ServerMessage] = deque()
        self._ready = asyncio.Event()
        self._overflowed = False

    def push(self, message: ServerMessage) -> None:
        if self._overflowed:
            return
        if isinstance(message, HandPointer):
            # An old position is worthless once there is a newer one.
            for index, pending in enumerate(self._pending):
                if isinstance(pending, HandPointer):
                    del self._pending[index]
                    break
        self._pending.append(message)
        if len(self._pending) > MAX_PENDING_MESSAGES:
            # Dropping the client beats silently losing a click or a status.
            self._overflowed = True
            self._pending.clear()
        self._ready.set()

    async def next_message(self) -> ServerMessage | None:
        """The next message, or None if this client fell too far behind."""
        while not self._pending and not self._overflowed:
            self._ready.clear()
            await self._ready.wait()
        return None if self._overflowed else self._pending.popleft()


class TrackingManager:
    """Use as `async with`; leaving the block stops the source.

    Requests only record what is wanted. One task makes reality match it, so
    starts and stops never overlap and a quick series ends in the last wish.
    """

    def __init__(self, factory: SourceFactory) -> None:
        self._factory = factory
        self._clients: set[TrackingClient] = set()
        # The camera each client asked for; the newest request comes last.
        self._requesting: dict[TrackingClient, int] = {}
        self._running: int | None = None  # camera of the current source
        self._source: TrackingSource | None = None
        self._generation = 0
        self._retry = False
        self._closing = False
        self._status = TrackingStatus(state="off")
        self._changed = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> "TrackingManager":
        self._task = asyncio.create_task(self._reconcile())
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        self._closing = True
        self._changed.set()
        if self._task is not None:
            await self._task

    def connect(self) -> TrackingClient:
        client = TrackingClient()
        client.push(self._status)
        self._clients.add(client)
        return client

    def disconnect(self, client: TrackingClient) -> None:
        self._clients.discard(client)
        self.request_stop(client)

    def request_start(self, client: TrackingClient, camera: int) -> None:
        self._requesting.pop(client, None)
        self._requesting[client] = camera
        # Asking again for a camera that failed means: try again.
        if self._status.state == "error" and camera == self._running:
            self._retry = True
        self._changed.set()

    def request_stop(self, client: TrackingClient) -> None:
        self._requesting.pop(client, None)
        self._changed.set()

    def _wanted_camera(self) -> int | None:
        if self._closing or not self._requesting:
            return None
        return next(reversed(self._requesting.values()))

    async def _reconcile(self) -> None:
        while True:
            await self._changed.wait()
            self._changed.clear()
            while self._retry or self._wanted_camera() != self._running:
                self._retry = False
                await self._stop_source()
                camera = self._wanted_camera()
                if camera is not None:
                    await self._start_source(camera)
            if self._closing:
                return

    async def _start_source(self, camera: int) -> None:
        loop = asyncio.get_running_loop()
        self._generation += 1
        generation = self._generation

        def emit(message: ServerMessage) -> None:
            try:
                loop.call_soon_threadsafe(self._deliver, generation, message)
            except RuntimeError:
                pass  # the loop is closed: the server is exiting

        self._running = camera
        self._set_status(TrackingStatus(state="starting", camera=camera))
        try:
            self._source = self._factory()
            await asyncio.to_thread(self._source.start, camera, emit)
        except Exception:
            logger.exception("Could not start the tracking source")
            self._set_status(
                TrackingStatus(state="error", error="tracking_failed", camera=camera)
            )

    async def _stop_source(self) -> None:
        if self._running is None:
            return
        self._generation += 1  # ignore whatever the old source still sends
        source, self._source = self._source, None
        if source is not None:
            try:
                await asyncio.to_thread(source.stop)
            except Exception:
                logger.exception("Could not stop the tracking source")
        self._running = None
        self._set_status(TrackingStatus(state="off"))

    def _deliver(self, generation: int, message: ServerMessage) -> None:
        if generation != self._generation:
            return
        if isinstance(message, TrackingStatus):
            self._set_status(message)
            return
        for client in self._requesting:
            client.push(message)

    def _set_status(self, status: TrackingStatus) -> None:
        if status == self._status:
            return
        self._status = status
        for client in self._clients:
            client.push(status)
