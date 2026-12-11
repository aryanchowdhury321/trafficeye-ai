"""Storage backend factory selecting LocalStorage or S3Storage from settings."""

from app.core.config import Settings, get_settings
from app.storage.base import StorageBackend
from app.storage.local import LocalStorageBackend
from app.storage.s3 import S3StorageBackend


def get_storage_backend(settings: Settings | None = None) -> StorageBackend:
    """Instantiate configured StorageBackend."""
    cfg = settings or get_settings()
    if cfg.evidence_storage == "s3":
        return S3StorageBackend(
            bucket=cfg.s3_bucket,
            endpoint_url=cfg.s3_endpoint_url,
            access_key=cfg.s3_access_key,
            secret_key=cfg.s3_secret_key,
            region=cfg.s3_region,
        )
    return LocalStorageBackend(cfg.evidence_dir)
