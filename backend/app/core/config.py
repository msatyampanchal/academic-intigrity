"""Typed settings. Secrets have no defaults, so a misconfigured deployment fails at start-up."""

import base64
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    platform_name: str = "Academic Integrity Platform"
    public_url: str = "http://localhost:3000"

    database_url: str
    redis_url: str
    celery_eager: bool = False

    jwt_secret: SecretStr
    # "id:base64key[,id:base64key...]". The first key encrypts; the others still decrypt.
    master_keys: SecretStr
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    cookie_secure: bool = True
    require_admin_mfa: bool = True

    storage_backend: Literal["local", "s3"] = "local"
    storage_local_path: Path = Path("./var/storage")
    s3_bucket: str = ""
    s3_region: str = "ap-south-1"
    s3_endpoint_url: str | None = None
    download_url_seconds: int = 120

    max_upload_mb: int = 25
    max_pages: int = 1000
    embedding_model_path: Path = Path("./var/models/all-MiniLM-L6-v2")
    clamav_host: str = ""
    clamav_port: int = 3310

    email_backend: Literal["smtp", "file"] = "file"
    email_from: str = "no-reply@example.org"
    email_file_path: Path = Path("./var/outbox")
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_starttls: bool = False

    rate_limit_enabled: bool = True

    @field_validator("jwt_secret")
    @classmethod
    def _strong_secret(cls, v: SecretStr) -> SecretStr:
        if len(v.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return v

    @model_validator(mode="after")
    def _check(self) -> "Settings":
        self.master_key_ring()
        if self.storage_backend == "s3" and not self.s3_bucket:
            raise ValueError("S3_BUCKET is required when STORAGE_BACKEND=s3")
        if self.environment == "production":
            problems = [
                name
                for name, bad in {
                    "COOKIE_SECURE must be true": not self.cookie_secure,
                    "PUBLIC_URL must be https": not self.public_url.startswith("https://"),
                    "EMAIL_BACKEND must be smtp": self.email_backend != "smtp",
                    "RATE_LIMIT_ENABLED must be true": not self.rate_limit_enabled,
                    "CELERY_EAGER must be false": self.celery_eager,
                }.items()
                if bad
            ]
            if problems:
                raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self

    def master_key_ring(self) -> dict[str, bytes]:
        ring: dict[str, bytes] = {}
        for item in self.master_keys.get_secret_value().split(","):
            key_id, sep, encoded = item.strip().partition(":")
            key = base64.b64decode(encoded, validate=True) if sep else b""
            if not key_id or len(key) != 32:
                raise ValueError("MASTER_KEYS entries must look like id:<base64 of 32 bytes>")
            ring[key_id] = key
        return ring

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
