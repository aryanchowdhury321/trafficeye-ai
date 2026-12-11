"""Violation and ViolationType ORM models."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy import (
    Enum as SAEnum,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDTimestampMixin
from app.db.types import GUID, JSONBType


class ViolationStatus(StrEnum):
    """Human-in-the-loop review status."""

    PENDING_REVIEW = "pending_review"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    CHALLAN_ISSUED = "challan_issued"


class ViolationType(UUIDTimestampMixin, Base):
    """Configurable violation rule definitions and default fines."""

    __tablename__ = "violation_types"

    code: Mapped[str] = mapped_column(
        String(48), unique=True, index=True, nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    default_fine: Mapped[float] = mapped_column(
        Numeric(10, 2), default=500.0, nullable=False
    )
    severity: Mapped[str] = mapped_column(String(24), default="medium", nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Violation(UUIDTimestampMixin, Base):
    """Detected traffic violation event awaiting or past human review."""

    __tablename__ = "violations"

    violation_code: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    camera_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True
    )
    video_upload_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("video_uploads.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("vehicles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    track_id: Mapped[int] = mapped_column(Integer, nullable=False)
    plate_number: Mapped[str | None] = mapped_column(
        String(32), index=True, nullable=True
    )
    plate_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    vehicle_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    signal_state_at_event: Mapped[str | None] = mapped_column(String(24), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONBType(), default=dict, nullable=False
    )
    status: Mapped[ViolationStatus] = mapped_column(
        SAEnum(
            ViolationStatus,
            name="violation_status",
            values_callable=lambda x: [e.value for e in x],
        ),
        default=ViolationStatus.PENDING_REVIEW,
        nullable=False,
        index=True,
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    fine_amount: Mapped[float] = mapped_column(
        Numeric(10, 2), default=0.0, nullable=False
    )
    is_manual_review_required: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )
