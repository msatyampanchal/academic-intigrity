"""Private object storage. Callers only see plaintext bytes; everything at rest is encrypted."""

import contextlib
import os
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings
from app.core.crypto import decrypt, encrypt


class ObjectMissing(Exception):
    pass


class Backend(Protocol):
    def write(self, key: str, data: bytes) -> None: ...
    def read(self, key: str) -> bytes: ...
    def remove(self, key: str) -> None: ...  # succeeds if the object is already gone


class LocalBackend:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("storage key escapes the storage root")
        return path

    def write(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        tmp.replace(path)

    def read(self, key: str) -> bytes:
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError as exc:
            raise ObjectMissing(key) from exc

    def remove(self, key: str) -> None:
        with contextlib.suppress(FileNotFoundError):
            self._path(key).unlink()


class S3Backend:
    def __init__(self, bucket: str, region: str, endpoint_url: str | None):
        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=endpoint_url,
            config=Config(connect_timeout=5, read_timeout=30, retries={"max_attempts": 3}),
        )

    def write(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType="application/octet-stream")

    def read(self, key: str) -> bytes:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except ClientError as exc:
            if exc.response["Error"]["Code"] in {"NoSuchKey", "404"}:
                raise ObjectMissing(key) from exc
            raise

    def remove(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


class EncryptedStorage:
    def __init__(self, backend: Backend):
        self.backend = backend

    def put(self, key: str, plaintext: bytes) -> None:
        self.backend.write(key, encrypt(plaintext, context=key))

    def get(self, key: str) -> bytes:
        return decrypt(self.backend.read(key), context=key)

    def delete(self, key: str) -> None:
        self.backend.remove(key)


@lru_cache
def get_storage() -> EncryptedStorage:
    s = get_settings()
    backend: Backend = (
        S3Backend(s.s3_bucket, s.s3_region, s.s3_endpoint_url)
        if s.storage_backend == "s3"
        else LocalBackend(s.storage_local_path)
    )
    return EncryptedStorage(backend)
