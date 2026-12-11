"""Violation, Evidence, and review workflow schemas."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.evidence import EvidenceType
from app.models.violation import ViolationStatus


class EvidenceRead(BaseModel):
    """Evidence file metadata + secure download URL + SHA-256 integrity hash."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    violation_id: uuid.UUID
    type: EvidenceType
    storage_path: str
    mime_type: str
    file_size: int
    sha256: str
    url: str
    created_at: datetime


class ViolationRead(BaseModel):
    """Violation summary item."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    violation_code: str
    camera_id: uuid.UUID
    camera_name: str | None = None
    video_upload_id: uuid.UUID | None
    vehicle_id: uuid.UUID | None
    track_id: int
    plate_number: str | None
    plate_confidence: float | None
    vehicle_type: str
    detected_at: datetime
    confidence: float
    signal_state_at_event: str | None
    details: dict[str, Any]
    status: ViolationStatus
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    review_notes: str | None
    fine_amount: float
    is_manual_review_required: bool
    thumbnail_url: str | None = None
    created_at: datetime


class ViolationDetailRead(ViolationRead):
    """Detailed violation record with full evidence list and camera location."""

    camera_location: str | None = None
    camera_latitude: float | None = None
    camera_longitude: float | None = None
    evidence: list[EvidenceRead] = Field(default_factory=list)


class ViolationReviewRequest(BaseModel):
    """Single violation human review action."""

    action: Literal["confirm", "reject"]
    plate_number: str | None = Field(default=None, max_length=32)
    review_notes: str | None = Field(default=None, max_length=1000)


class ViolationBulkReviewRequest(BaseModel):
    """Bulk confirm/reject request across multiple violations."""

    violation_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    action: Literal["confirm", "reject"]
    review_notes: str | None = Field(default=None, max_length=1000)


class IntegrityVerifyResult(BaseModel):
    """SHA-256 verification check result for an evidence artifact."""

    evidence_id: uuid.UUID
    expected_sha256: str
    actual_sha256: str
    verified: bool
