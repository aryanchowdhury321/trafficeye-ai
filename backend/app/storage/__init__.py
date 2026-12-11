"""Pluggable evidence and upload storage backends (LocalStorage & S3Storage)."""

from app.storage.base import StorageBackend
from app.storage.local import LocalStorageBackend
from app.storage.s3 import S3StorageBackend

__all__ = ["LocalStorageBackend", "S3StorageBackend", "StorageBackend"]
