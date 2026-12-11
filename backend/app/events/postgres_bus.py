"""PostgreSQL LISTEN/NOTIFY EventBus implementation."""

import asyncio
import json
import logging
from typing import Any

import asyncpg

from app.events.bus import BusEvent, EventBus, EventHandler

logger = logging.getLogger(__name__)
CHANNEL_NAME = "trafficeye_events"


class PostgresEventBus(EventBus):
    """Uses PostgreSQL LISTEN/NOTIFY to fan out events across API and worker processes."""

    def __init__(self, database_url: str) -> None:
        # asyncpg expects postgresql:// rather than postgresql+asyncpg://
        self._dsn = database_url.replace("postgresql+asyncpg://", "postgresql://")
        self._subscribers: set[EventHandler] = set()
        self._conn: asyncpg.Connection | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def add_subscriber(self, handler: EventHandler) -> None:
        self._subscribers.add(handler)

    def remove_subscriber(self, handler: EventHandler) -> None:
        self._subscribers.discard(handler)

    def _on_notify(self, _conn: Any, _pid: int, _channel: str, payload: str) -> None:
        try:
            raw = json.loads(payload)
            event = BusEvent(
                event_type=str(raw.get("event", "unknown")),
                payload=dict(raw.get("data", {})),
                timestamp=str(raw.get("timestamp", "")),
            )
        except (json.JSONDecodeError, TypeError):
            return

        if self._loop is not None:
            for handler in list(self._subscribers):
                self._loop.create_task(self._invoke(handler, event))

    @staticmethod
    async def _invoke(handler: EventHandler, event: BusEvent) -> None:
        await handler(event)

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        try:
            self._conn = await asyncpg.connect(self._dsn)
            await self._conn.add_listener(CHANNEL_NAME, self._on_notify)
        except Exception as exc:
            logger.warning(
                "PostgresEventBus listener unavailable (%s); falling back locally", exc
            )
            self._conn = None

    async def stop(self) -> None:
        if self._conn is not None:
            try:
                await self._conn.remove_listener(CHANNEL_NAME, self._on_notify)
                await self._conn.close()
            except Exception:
                pass
            self._conn = None
        self._subscribers.clear()

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        event = BusEvent(event_type=event_type, payload=payload)
        encoded = json.dumps(event.to_dict(), default=str)
        if self._conn is not None:
            try:
                await self._conn.execute(
                    "SELECT pg_notify($1, $2)", CHANNEL_NAME, encoded
                )
                return
            except Exception as exc:
                logger.warning("pg_notify failed (%s); delivering directly", exc)

        for handler in list(self._subscribers):
            await handler(event)
