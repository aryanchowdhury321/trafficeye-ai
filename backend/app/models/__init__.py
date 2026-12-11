"""Central import registry for all SQLAlchemy ORM models."""

from app.models.audit import AuditLog, ReportJob, SystemSetting
from app.models.camera import Camera, CameraSourceType, CameraStatus, SignalMode
from app.models.evidence import Evidence, EvidenceType
from app.models.stats import CameraHealthLog, TrafficStat
from app.models.user import User, UserRole
from app.models.vehicle import Vehicle
from app.models.video_upload import VideoUpload, VideoUploadStatus
from app.models.violation import Violation, ViolationStatus, ViolationType

__all__ = [
    "AuditLog",
    "Camera",
    "CameraHealthLog",
    "CameraSourceType",
    "CameraStatus",
    "Evidence",
    "EvidenceType",
    "ReportJob",
    "SignalMode",
    "SystemSetting",
    "TrafficStat",
    "User",
    "UserRole",
    "Vehicle",
    "VideoUpload",
    "VideoUploadStatus",
    "Violation",
    "ViolationStatus",
    "ViolationType",
]
