"""Local filesystem storage backend with path-traversal protection."""

from pathlib import Path

from app.storage.base import StorageBackend


class LocalStorageBackend(StorageBackend):
    """Stores evidence and upload files safely within a configured root directory."""

    def __init__(self, root_dir: str | Path) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, relative_path: str) -> Path:
        clean = relative_path.lstrip("/\\")
        target = (self.root / clean).resolve()
        if not target.is_relative_to(self.root):
            raise ValueError(
                f"Unsafe storage path traversal attempted: {relative_path}"
            )
        return target

    def save_bytes(
        self,
        relative_path: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        del content_type
        target = self._safe_path(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return str(target.relative_to(self.root)).replace("\\", "/")

    def read_bytes(self, relative_path: str) -> bytes:
        target = self._safe_path(relative_path)
        return target.read_bytes()

    def resolve_local_path(self, relative_path: str) -> Path | None:
        return self._safe_path(relative_path)

    def exists(self, relative_path: str) -> bool:
        return self._safe_path(relative_path).is_file()

    def delete(self, relative_path: str) -> None:
        target = self._safe_path(relative_path)
        if target.is_file():
            target.unlink()
