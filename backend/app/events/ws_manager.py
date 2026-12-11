"""WebSocket connection manager and live camera frame relay."""

import asyncio
import base64
import logging
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

from app.core.config import Settings, get_settings
from app.events.bus import BusEvent, EventBus
from app.events.memory_bus import MemoryEventBus
from app.events.postgres_bus import PostgresEventBus

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Manages /ws/events clients and live annotated camera frame streams."""

    def __init__(self) -> None:
        self.event_clients: set[WebSocket] = set()
        self.frame_clients: dict[str, set[WebSocket]] = defaultdict(set)
        self.latest_frames: dict[str, bytes] = {}
        self.frame_events: dict[str, asyncio.Event] = defaultdict(asyncio.Event)
        self._lock = asyncio.Lock()

    async def connect_events(self, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self.event_clients.add(ws)

    async def disconnect_events(self, ws: WebSocket) -> None:
        async with self._lock:
            self.event_clients.discard(ws)

    async def broadcast_event(self, event: BusEvent) -> None:
        msg = event.to_dict()
        dead: list[WebSocket] = []
        async with self._lock:
            clients = list(self.event_clients)
        for ws in clients:
            try:
                await ws.send_json(msg)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self.event_clients.discard(ws)

    async def connect_camera_frames(self, camera_id: str, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self.frame_clients[camera_id].add(ws)

    async def disconnect_camera_frames(self, camera_id: str, ws: WebSocket) -> None:
        async with self._lock:
            self.frame_clients[camera_id].discard(ws)

    async def push_camera_frame(self, camera_id: str, jpeg_bytes: bytes) -> None:
        self.latest_frames[camera_id] = jpeg_bytes
        self.frame_events[camera_id].set()
        self.frame_events[camera_id].clear()

        async with self._lock:
            clients = list(self.frame_clients.get(camera_id, set()))
        if not clients:
            return

        b64 = base64.b64encode(jpeg_bytes).decode("ascii")
        payload: dict[str, Any] = {"camera_id": camera_id, "image_b64": b64}
        dead: list[WebSocket] = []
        for ws in clients:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self.frame_clients[camera_id].discard(ws)


def create_event_bus(settings: Settings | None = None) -> EventBus:
    """Build EventBus matching the configured database dialect."""
    cfg = settings or get_settings()
    if cfg.is_sqlite:
        return MemoryEventBus()
    return PostgresEventBus(cfg.database_url)


ws_manager = WebSocketManager()
_event_bus: EventBus | None = None


def get_event_bus() -> EventBus:
    """Return active application EventBus singleton."""
    global _event_bus
    if _event_bus is None:
        _event_bus = create_event_bus()
        _event_bus.add_subscriber(ws_manager.broadcast_event)
    return _event_bus


def set_event_bus(bus: EventBus) -> None:
    """Override the global EventBus singleton (useful in app lifespan and tests)."""
    global _event_bus
    _event_bus = bus
    _event_bus.add_subscriber(ws_manager.broadcast_event)
