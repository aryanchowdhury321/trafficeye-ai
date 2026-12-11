"""Database initialization and idempotent seed helpers."""

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.models.audit import SystemSetting
from app.models.user import User, UserRole
from app.models.violation import ViolationType

logger = logging.getLogger(__name__)

DEFAULT_VIOLATION_TYPES = [
    {
        "code": "RED_LIGHT",
        "display_name": "Red-Light Jumping",
        "description": (
            "Vehicle crossed the stop line and entered the junction while the signal was RED."
        ),
        "default_fine": 1000.0,
        "severity": "high",
        "is_enabled": True,
    },
    {
        "code": "WRONG_WAY",
        "display_name": "Wrong-Way Driving",
        "description": "Vehicle travelled opposite to the calibrated lane direction vector.",
        "default_fine": 1500.0,
        "severity": "high",
        "is_enabled": True,
    },
    {
        "code": "NO_HELMET",
        "display_name": "Riding Without Helmet",
        "description": "Motorcycle rider or pillion detected without a protective helmet.",
        "default_fine": 500.0,
        "severity": "medium",
        "is_enabled": True,
    },
    {
        "code": "OVER_SPEED",
        "display_name": "Over-Speeding",
        "description": "Estimated vehicle speed exceeded the calibrated lane speed limit.",
        "default_fine": 2000.0,
        "severity": "high",
        "is_enabled": False,
    },
    {
        "code": "TRIPLE_RIDING",
        "display_name": "Triple Riding",
        "description": "Three or more riders detected on a single two-wheeler.",
        "default_fine": 1000.0,
        "severity": "medium",
        "is_enabled": False,
    },
    {
        "code": "STOP_LINE",
        "display_name": "Stop-Line Crossing",
        "description": (
            "Vehicle stopped on or over the junction stop line while the signal was RED."
        ),
        "default_fine": 500.0,
        "severity": "low",
        "is_enabled": False,
    },
]

DEFAULT_SYSTEM_SETTINGS = {
    "general": {
        "timezone": "Asia/Kolkata",
        "retention_days": 90,
        "blur_bystanders": False,
        "plate_country": "IN",
    },
    "notifications": {
        "alert_on_camera_offline": True,
        "offline_missed_heartbeats": 3,
        "min_confidence_alert": 0.5,
    },
    "thresholds": {
        "red_light_grace_seconds": 0.5,
        "wrong_way_angle_deg": 120.0,
        "helmet_window_frames": 10,
        "helmet_min_hits": 6,
        "ocr_min_confidence": 0.65,
    },
}


async def seed_defaults(db: AsyncSession, settings: Settings | None = None) -> None:
    """Seed violation types, default system settings, and initial admin user idempotently."""
    cfg = settings or get_settings()

    for vt_data in DEFAULT_VIOLATION_TYPES:
        existing = await db.execute(
            select(ViolationType).where(ViolationType.code == vt_data["code"])
        )
        if existing.scalar_one_or_none() is None:
            db.add(ViolationType(**vt_data))

    for key, val in DEFAULT_SYSTEM_SETTINGS.items():
        existing_setting = await db.execute(
            select(SystemSetting).where(SystemSetting.key == key)
        )
        if existing_setting.scalar_one_or_none() is None:
            db.add(SystemSetting(key=key, value=val))

    if cfg.admin_email and cfg.admin_password:
        existing_admin = await db.execute(
            select(User).where(User.email == cfg.admin_email)
        )
        if existing_admin.scalar_one_or_none() is None:
            db.add(
                User(
                    full_name=cfg.admin_full_name,
                    email=cfg.admin_email,
                    password_hash=hash_password(cfg.admin_password),
                    role=UserRole.ADMIN,
                    is_active=True,
                )
            )
            logger.info("Seeded initial admin user: %s", cfg.admin_email)

    await db.commit()
