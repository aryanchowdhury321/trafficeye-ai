"""Video upload and processing schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.video_upload import VideoUploadStatus


class VideoUploadRead(BaseModel):
    """Uploaded video job representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    camera_id: uuid.UUID | None
    original_filename: str
    storage_path: str
    annotated_storage_path: str | None
    duration_s: float | None
    fps: float | None
    status: VideoUploadStatus
    progress_pct: float
    error_message: str | None
    uploaded_by: uuid.UUID | None
    processed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class VideoProcessRequest(BaseModel):
    """Parameters to enqueue processing on an uploaded video."""

    camera_id: uuid.UUID | None = None
