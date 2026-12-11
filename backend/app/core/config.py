"""Application settings loaded from environment variables and .env files."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Typed runtime configuration for TrafficEye AI backend."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "TrafficEye AI"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    debug: bool = False

    database_url: str = Field(
        default="sqlite+aiosqlite:///./trafficeye_dev.db",
        description="Async SQLAlchemy database URL (PostgreSQL 16 in production).",
    )

    jwt_secret: str = Field(
        default="dev-local-jwt-secret-key-trafficeye-2026-please-change-in-prod",
        min_length=16,
    )
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_min: int = 30
    jwt_refresh_ttl_days: int = 7

    encryption_key: str = ""
    internal_api_token: str = "dev-internal-worker-token-2026"

    admin_email: str = "admin@trafficeye.ai"
    admin_password: str = "Admin@123"
    admin_full_name: str = "System Administrator"

    evidence_storage: Literal["local", "s3"] = "local"
    evidence_dir: str = str(ROOT_DIR / "evidence")
    upload_dir: str = str(ROOT_DIR / "uploads")
    reports_dir: str = str(ROOT_DIR / "reports_output")

    s3_endpoint_url: str = ""
    s3_bucket: str = "trafficeye-evidence"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "ap-south-1"

    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    )

    device: str = "auto"
    yolo_vehicle_weights: str = str(ROOT_DIR / "ai_engine" / "weights" / "yolo11n.pt")
    yolo_plate_weights: str = str(
        ROOT_DIR / "ai_engine" / "weights" / "plate_yolo11n.pt"
    )
    yolo_helmet_weights: str = str(
        ROOT_DIR / "ai_engine" / "weights" / "helmet_yolo11n.pt"
    )
    tracker: Literal["bytetrack", "deepsort"] = "bytetrack"

    timezone: str = "Asia/Kolkata"
    retention_days: int = 90
    log_level: str = "INFO"
    backend_internal_url: str = "http://127.0.0.1:8000"

    @field_validator("cors_origins")
    @classmethod
    def _strip_origins(cls, v: str) -> str:
        return v.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        """Return True when configured with an async SQLite URL."""
        return self.database_url.startswith("sqlite")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
