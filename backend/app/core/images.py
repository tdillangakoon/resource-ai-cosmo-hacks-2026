"""Upload validation and sanitising. Re-encoding drops EXIF, so GPS location never reaches storage."""

import io

from fastapi import HTTPException, status
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_SIDE_PX = 1600
# Check the real file signature, not just the client-supplied content type
SIGNATURES = {
    "image/jpeg": lambda b: b.startswith(b"\xff\xd8\xff"),
    "image/png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
    "image/webp": lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP",
}


def validate_upload(data: bytes, content_type: str | None) -> None:
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Image must be under 5 MB")
    check = SIGNATURES.get(content_type or "")
    if check is None or not check(data):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a JPEG, PNG or WebP image")


def sanitize_image(data: bytes) -> bytes:
    """Decode, apply EXIF rotation, downscale, re-encode as JPEG with no metadata."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=85, optimize=True)  # no exif= argument => none written
            return out.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as e:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Could not read that image") from e
