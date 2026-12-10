"""Image embeddings from CLIP on Replicate, for finding products by picture or by words."""

import io
import logging
import time
from typing import List, Optional

import replicate
from replicate.exceptions import ReplicateError

from core.config import settings

MODEL = "openai/clip"
DIMENSIONS = 768

log = logging.getLogger(__name__)


def embed_image(data: bytes) -> Optional[List[float]]:
    """None when Replicate is not set up or fails: the image upload stands either way."""
    if not settings.replicate_api_token:
        return None
    client = replicate.Client(api_token=settings.replicate_api_token)
    for attempt in range(3):
        try:
            return client.run(MODEL, input={"image": io.BytesIO(data)})["embedding"]
        except ReplicateError as error:
            # low-credit accounts get ~6 predictions a minute; wait out the limit
            if error.status == 429 and attempt < 2:
                time.sleep(11)
                continue
            log.exception("Image embedding failed")
        except Exception:  # network or model errors: no embedding this time
            log.exception("Image embedding failed")
        return None
