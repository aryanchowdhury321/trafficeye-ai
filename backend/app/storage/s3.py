"""S3-compatible (AWS S3 / MinIO) storage backend."""

from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

from app.storage.base import StorageBackend


class S3StorageBackend(StorageBackend):
    """Stores evidence and uploads in an S3-compatible bucket."""

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str = "",
        access_key: str = "",
        secret_key: str = "",
        region: str = "ap-south-1",
    ) -> None:
        self.bucket = bucket
        kwargs: dict[str, Any] = {"region_name": region}
        if endpoint_url:
            kwargs["endpoint_url"] = endpoint_url
        if access_key and secret_key:
            kwargs["aws_access_key_id"] = access_key
            kwargs["aws_secret_access_key"] = secret_key
        self._client = boto3.client("s3", **kwargs)

    @staticmethod
    def _clean_key(relative_path: str) -> str:
        cleaned = relative_path.replace("\\", "/").lstrip("/")
        if ".." in Path(cleaned).parts:
            raise ValueError(f"Unsafe S3 key path: {relative_path}")
        return cleaned

    def save_bytes(
        self,
        relative_path: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        key = self._clean_key(relative_path)
        self._client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return key

    def read_bytes(self, relative_path: str) -> bytes:
        key = self._clean_key(relative_path)
        resp = self._client.get_object(Bucket=self.bucket, Key=key)
        return bytes(resp["Body"].read())

    def resolve_local_path(self, relative_path: str) -> Path | None:
        del relative_path
        return None

    def exists(self, relative_path: str) -> bool:
        key = self._clean_key(relative_path)
        try:
            self._client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError:
            return False

    def delete(self, relative_path: str) -> None:
        key = self._clean_key(relative_path)
        self._client.delete_object(Bucket=self.bucket, Key=key)
