"""Unit tests for LocalStorageBackend."""

from pathlib import Path

import pytest

from app.storage.local import LocalStorageBackend


def test_local_storage_crud_and_traversal_guard(tmp_path: Path) -> None:
    storage = LocalStorageBackend(tmp_path / "evidence")
    rel = storage.save_bytes("cam1/2026/12/06/v1/snap.jpg", b"jpeg-bytes", "image/jpeg")
    assert rel == "cam1/2026/12/06/v1/snap.jpg"
    assert storage.exists(rel) is True
    assert storage.read_bytes(rel) == b"jpeg-bytes"

    local_path = storage.resolve_local_path(rel)
    assert local_path is not None and local_path.is_file()

    storage.delete(rel)
    assert storage.exists(rel) is False

    with pytest.raises(ValueError, match="traversal"):
        storage.save_bytes("../../outside.txt", b"bad")
