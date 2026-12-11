"""Evidence ORM model."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow
from app.db.types import GUID


class EvidenceType(StrEnum):
    """Types of evidence captured per violation."""

    ANNOTATED_SNAPSHOT = "annotated_snapshot"
    ORIGINAL_FRAME = "original_frame"
    VEHICLE_CROP = "vehicle_crop"
    PLATE_CROP = "plate_crop"
    VIDEO_CLIP = "video_clip"


class Evidence(Base):
    """Stored evidence artifact with SHA-256 tamper-verification hash."""

    __tablename__ = "evidence"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    violation_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("violations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    type: Mapped[EvidenceType] = mapped_column(
        SAEnum(
            EvidenceType,
            name="evidence_type",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
    )
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(96), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
