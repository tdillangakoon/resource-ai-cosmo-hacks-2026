import hashlib
import time
import uuid
from pathlib import Path
from typing import Protocol

import httpx
from fastapi import HTTPException, status

from app.core.config import get_settings


class Storage(Protocol):
    def save(self, data: bytes) -> str:
        """Store a (already sanitised) JPEG and return its public URL."""


class LocalStorage:
    """Dev only. Files are served from /media by the app itself."""

    def __init__(self, media_dir: str, public_base_url: str):
        self.dir = Path(media_dir)
        self.base = public_base_url.rstrip("/")

    def save(self, data: bytes) -> str:
        self.dir.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}.jpg"
        (self.dir / name).write_bytes(data)
        return f"{self.base}/media/{name}"


class CloudinaryStorage:
    def __init__(self, cloud: str, key: str, secret: str, transport: httpx.BaseTransport | None = None):
        self.cloud, self.key, self.secret = cloud, key, secret
        self._http = httpx.Client(timeout=30, transport=transport)

    def save(self, data: bytes) -> str:
        ts = int(time.time())
        folder = "resource"
        signature = hashlib.sha1(f"folder={folder}&timestamp={ts}{self.secret}".encode()).hexdigest()
        try:
            r = self._http.post(
                f"https://api.cloudinary.com/v1_1/{self.cloud}/image/upload",
                data={"api_key": self.key, "timestamp": ts, "folder": folder, "signature": signature},
                files={"file": ("image.jpg", data, "image/jpeg")},
            )
            r.raise_for_status()
            return r.json()["secure_url"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Image storage is unavailable, try again") from e


def get_storage() -> Storage:
    """FastAPI dependency; tests override it."""
    s = get_settings()
    if s.cloudinary_cloud_name and s.cloudinary_api_key and s.cloudinary_api_secret:
        return CloudinaryStorage(s.cloudinary_cloud_name, s.cloudinary_api_key, s.cloudinary_api_secret)
    return LocalStorage(s.media_dir, s.public_base_url)
