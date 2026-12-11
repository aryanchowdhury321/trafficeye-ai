"""Health check response schema."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ComponentHealth(BaseModel):
    """Status of an individual infrastructure dependency."""

    status: Literal["ok", "degraded", "error"]
    detail: str = ""


class HealthResponse(BaseModel):
    """Overall service health summary."""

    status: Literal["healthy", "degraded", "unhealthy"]
    version: str
    timestamp: datetime
    database: ComponentHealth
    storage: ComponentHealth
    workers: ComponentHealth
