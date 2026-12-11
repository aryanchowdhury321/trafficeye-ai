"""In-memory async EventBus for single-process dev, SQLite mode, and testing."""

import logging
from typing import Any

from app.events.bus import BusEvent, EventBus, EventHandler

logger = logging.getLogger(__name__)


class MemoryEventBus(EventBus):
    """Dispatches published events directly to registered async handlers."""

    def __init__(self) -> None:
        self._subscribers: set[EventHandler] = set()

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        self._subscribers.clear()

    def add_subscriber(self, handler: EventHandler) -> None:
        self._subscribers.add(handler)

    def remove_subscriber(self, handler: EventHandler) -> None:
        self._subscribers.discard(handler)

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        event = BusEvent(event_type=event_type, payload=payload)
        for handler in list(self._subscribers):
            try:
                await handler(event)
            except Exception:
                logger.exception("EventBus subscriber failed for %s", event_type)
