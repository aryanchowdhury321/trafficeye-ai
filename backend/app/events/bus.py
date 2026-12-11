"""Abstract EventBus interface and shared event payload structure."""

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass(slots=True)
class BusEvent:
    """Typed real-time event distributed across backend and WebSocket clients."""

    event_type: str
    payload: dict[str, Any]
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_dict(self) -> dict[str, Any]:
        """Serialize event for JSON/WebSocket transport."""
        return {
            "event": self.event_type,
            "timestamp": self.timestamp,
            "data": self.payload,
        }


EventHandler = Callable[[BusEvent], Awaitable[None]]


class EventBus(ABC):
    """Pluggable pub/sub bus (InMemory, Postgres LISTEN/NOTIFY, or Redis)."""

    @abstractmethod
    async def start(self) -> None:
        """Start any background listener tasks."""

    @abstractmethod
    async def stop(self) -> None:
        """Stop listener tasks and release connections."""

    @abstractmethod
    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        """Publish an event to all subscribers."""

    @abstractmethod
    def add_subscriber(self, handler: EventHandler) -> None:
        """Register an async callback invoked for every received event."""

    @abstractmethod
    def remove_subscriber(self, handler: EventHandler) -> None:
        """Unregister a previously registered callback."""
