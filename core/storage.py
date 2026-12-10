"""Images in a private Cloudflare R2 bucket. The database keeps only the file name (<uuid>.png)."""

import io
from functools import lru_cache
from typing import Optional
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException
from PIL import Image, ImageOps

from core.config import settings

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000  # a tiny file can decode to a huge image and exhaust memory
MAX_SIDE = 1200
LINK_SECONDS = 24 * 60 * 60


def is_configured() -> bool:
    return all(
        (
            settings.r2_account_id,
            settings.r2_bucket,
            settings.r2_access_key_id,
            settings.r2_secret_access_key,
        )
    )


@lru_cache
def _client():
    return boto3.client(
        "s3",
        endpoint_url=f"https://{settings.r2_account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=settings.r2_access_key_id,
        aws_secret_access_key=settings.r2_secret_access_key,
        region_name="auto",
        # R2 does not accept the extra checksums newer boto3 sends by default
        config=Config(
            signature_version="s3v4",
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def to_png(data: bytes) -> bytes:
    """Rejects anything that is not a real image; shrinks large ones."""
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Image must be 5 MB or smaller")
    try:
        image = Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"])
        if image.width * image.height > MAX_PIXELS:
            raise HTTPException(status_code=422, detail="Image dimensions are too large")
        image = ImageOps.exif_transpose(image).convert("RGBA")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise HTTPException(status_code=422, detail="Upload a PNG, JPEG or WebP image")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    output = io.BytesIO()
    image.save(output, "PNG", optimize=True)
    return output.getvalue()


def upload_image(data: bytes) -> str:
    """Returns the file name to store in the database."""
    png = to_png(data)
    if not is_configured():
        raise HTTPException(status_code=503, detail="Image storage is not set up")
    name = f"{uuid4()}.png"
    try:
        _client().put_object(Bucket=settings.r2_bucket, Key=name, Body=png, ContentType="image/png")
    except (BotoCoreError, ClientError):
        raise HTTPException(status_code=502, detail="Could not upload the image, try again")
    return name


def image_url(name: Optional[str]) -> Optional[str]:
    """A temporary link; the bucket itself is not public."""
    if not name or not is_configured():
        return None
    return _client().generate_presigned_url(
        "get_object", Params={"Bucket": settings.r2_bucket, "Key": name}, ExpiresIn=LINK_SECONDS
    )
