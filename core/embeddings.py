"""Image embeddings from CLIP on Replicate, for finding products by picture or by words."""

import io
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Optional

import replicate
from PIL import Image
from replicate.exceptions import ReplicateError

from core.config import settings

MODEL = "openai/clip"
DIMENSIONS = 768

# Each catalog photo is also stored zoomed in and cut off at the bottom,
# the way products show up in screenshots. Boxes are (left, top, right, bottom) fractions.
CATALOG_VIEWS = {
    "full": (0, 0, 1, 1),
    "center": (0.15, 0.15, 0.85, 0.85),
    "top": (0.1, 0, 0.9, 0.65),
}
# A tall screenshot of a post has its caption above the photo, so the lower part holds the product.
SCREENSHOT_VIEWS = [(0, 0.5, 1, 1), (0, 0.4, 1, 1)]
# Any screenshot has the page's header and buttons around the photo: the middle drops them.
CENTER_VIEW = CATALOG_VIEWS["center"]

log = logging.getLogger(__name__)


def catalog_views(png: bytes) -> Dict[str, bytes]:
    return {name: _crop(png, box) for name, box in CATALOG_VIEWS.items()}


def photo_views(png: bytes) -> List[bytes]:
    """The customer's photo and its middle, whatever its shape; a tall phone screenshot also its lower parts."""
    views = [png, _crop(png, CENTER_VIEW)]
    width, height = Image.open(io.BytesIO(png)).size
    if height > width * 1.1:
        views += [_crop(png, box) for box in SCREENSHOT_VIEWS]
    return views


def embed_images(images: List[bytes]) -> List[Optional[List[float]]]:
    """All at once, so three views take about as long as one."""
    with ThreadPoolExecutor(max_workers=len(images)) as pool:
        return list(pool.map(embed_image, images))


def _crop(png: bytes, box: tuple) -> bytes:
    if box == (0, 0, 1, 1):
        return png
    image = Image.open(io.BytesIO(png))
    left, top, right, bottom = box
    width, height = image.size
    out = io.BytesIO()
    image.crop((round(left * width), round(top * height), round(right * width), round(bottom * height))).save(out, "PNG")
    return out.getvalue()


def embed_image(data: bytes) -> Optional[List[float]]:
    """None when Replicate is not set up or fails: the image upload stands either way."""
    # a fresh stream per attempt: a retry must not resend an already-read file
    return _run(lambda: {"image": io.BytesIO(data)})


def embed_text(text: str) -> Optional[List[float]]:
    """Words in the same space as the images, so "red watch" finds the red watch's photo."""
    return _run(lambda: {"text": text})


def _run(model_input: Callable[[], dict]) -> Optional[List[float]]:
    if not settings.replicate_api_token:
        return None
    client = replicate.Client(api_token=settings.replicate_api_token)
    for attempt in range(3):
        try:
            return client.run(MODEL, input=model_input())["embedding"]
        except ReplicateError as error:
            # low-credit accounts get ~6 predictions a minute; wait out the limit
            if error.status == 429 and attempt < 2:
                time.sleep(11)
                continue
            log.exception("Image embedding failed")
        except Exception:  # network or model errors: no embedding this time
            log.exception("Image embedding failed")
        return None
