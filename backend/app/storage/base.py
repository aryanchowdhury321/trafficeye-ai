"""Abstract StorageBackend interface for evidence and uploaded video artifacts."""

from abc import ABC, abstractmethod
from pathlib import Path


class StorageBackend(ABC):
    """Common interface for local filesystem and S3/MinIO object storage."""

    @abstractmethod
    def save_bytes(
        self,
        relative_path: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Persist raw bytes under relative_path and return normalized storage key."""

    @abstractmethod
    def read_bytes(self, relative_path: str) -> bytes:
        """Read full file contents for relative_path."""

    @abstractmethod
    def resolve_local_path(self, relative_path: str) -> Path | None:
        """Return safe local filesystem Path if stored locally, else None."""

    @abstractmethod
    def exists(self, relative_path: str) -> bool:
        """Return True if artifact exists in storage."""

    @abstractmethod
    def delete(self, relative_path: str) -> None:
        """Remove artifact from storage if present."""
