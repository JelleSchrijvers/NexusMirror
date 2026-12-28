import asyncio
import logging
from contextlib import suppress
from urllib.parse import urlsplit

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.schemas.tracking import (
    CalibrationCommand,
    TrackingStart,
    client_message_adapter,
)
from app.tracking.manager import TrackingClient, TrackingManager

logger = logging.getLogger(__name__)

router = APIRouter(tags=["tracking"])

LOCAL_HOSTNAMES = frozenset({"localhost", "127.0.0.1", "::1"})
MAX_CLIENT_MESSAGE_LENGTH = 1024


def origin_allowed(origin: str | None) -> bool:
    """CORS does not protect WebSockets: a browser lets any website open one to
    this computer and only reports where it came from. Without this check, any
    page the user visits could switch on the camera.

    No Origin is allowed: browsers always send one, so this is a local tool,
    which could send any Origin it likes anyway. This relies on the server
    listening on 127.0.0.1 only.
    """
    if origin is None:
        return True
    try:
        parts = urlsplit(origin)
        hostname = parts.hostname
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and hostname in LOCAL_HOSTNAMES


@router.websocket("/ws/tracking")
async def tracking_socket(websocket: WebSocket) -> None:
    if not origin_allowed(websocket.headers.get("origin")):
        await websocket.close(code=1008)  # before accept: HTTP 403
        return
    manager: TrackingManager = websocket.app.state.tracking
    await websocket.accept()
    client = manager.connect()
    sender = asyncio.create_task(_send(websocket, client))
    try:
        await _receive(websocket, manager, client)
    finally:
        manager.disconnect(client)
        sender.cancel()
        # Not gather(): it can drop the message of an outer cancellation, and
        # anyio then no longer recognises that cancellation as its own.
        await asyncio.wait([sender])
        if not sender.cancelled():
            with suppress(WebSocketDisconnect):
                sender.result()


async def _receive(
    websocket: WebSocket, manager: TrackingManager, client: TrackingClient
) -> None:
    while True:
        event = await websocket.receive()
        if event["type"] == "websocket.disconnect":
            return
        text = event.get("text")
        if text is None or len(text) > MAX_CLIENT_MESSAGE_LENGTH:
            logger.debug("Ignored a binary or oversized tracking message")
            continue
        try:
            message = client_message_adapter.validate_json(text)
        except ValidationError:
            logger.debug("Ignored an invalid tracking message")
            continue
        if isinstance(message, TrackingStart):
            manager.request_start(client, message.camera, message.hands)
        elif isinstance(message, CalibrationCommand):
            manager.calibration(client, message.action)
        else:
            manager.request_stop(client)


async def _send(websocket: WebSocket, client: TrackingClient) -> None:
    while (message := await client.next_message()) is not None:
        await websocket.send_text(message.model_dump_json())
    await websocket.close(code=1013)  # "try again later": too slow to keep up
