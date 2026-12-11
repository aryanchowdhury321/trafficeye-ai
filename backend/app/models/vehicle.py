"""Vehicle ORM model."""

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDTimestampMixin, utcnow


class Vehicle(UUIDTimestampMixin, Base):
    """Tracked vehicle profile indexed by registration plate when readable."""

    __tablename__ = "vehicles"

    plate_number: Mapped[str | None] = mapped_column(
        String(32), index=True, nullable=True, unique=True
    )
    plate_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    vehicle_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    total_violations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
