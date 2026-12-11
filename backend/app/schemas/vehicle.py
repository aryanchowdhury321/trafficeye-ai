"""Vehicle profile and repeat-offender schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.violation import ViolationRead


class VehicleRead(BaseModel):
    """Vehicle registry item with repeat-offender indicator."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    plate_number: str | None
    plate_confidence: float | None
    vehicle_type: str
    first_seen_at: datetime
    last_seen_at: datetime
    total_violations: int
    is_repeat_offender: bool = False


class VehicleDetailRead(VehicleRead):
    """Vehicle profile paired with chronological violation history."""

    violations: list[ViolationRead] = []
