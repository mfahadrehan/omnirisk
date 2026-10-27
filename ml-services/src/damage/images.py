"""Getting a photo into the service: fetch bytes from a URL, decode, fix orientation, shrink.

Contract 1.3: services receive `fileUrl` (HTTP/HTTPS), plus a dev-only shortcut `file:///absolute/path`.
Anything that goes wrong becomes FileUnreachable, which the API turns into 422 `file_unreachable`.
"""
import io
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

from PIL import Image, ImageOps

MAX_SIDE = 960          # detection runs on a copy this size or smaller (training images were at most 960 px)
MAX_PIXELS = 50_000_000  # refuse absurdly large images (decompression-bomb guard)


class FileUnreachable(Exception):
    """The photo could not be fetched or decoded. The message is safe to show to the caller."""


def read_bytes(url: str, max_bytes: int, timeout: float = 10.0, allow_file_urls: bool = True) -> bytes:
    parsed = urlparse(url)
    if parsed.scheme == "file":
        if not allow_file_urls:
            raise FileUnreachable("file:// URLs are disabled")
        path = Path(url2pathname(parsed.path))
        try:
            if path.stat().st_size > max_bytes:
                raise FileUnreachable(f"file larger than {max_bytes // (1024 * 1024)} MB")
            return path.read_bytes()
        except FileUnreachable:
            raise
        except OSError:
            raise FileUnreachable("file not found or not readable") from None
    if parsed.scheme in ("http", "https"):
        req = urllib.request.Request(url, headers={"User-Agent": "omnirisk-damage-service"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read(max_bytes + 1)
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            raise FileUnreachable("could not download the file") from None
        if len(data) > max_bytes:
            raise FileUnreachable(f"file larger than {max_bytes // (1024 * 1024)} MB")
        return data
    raise FileUnreachable("unsupported URL scheme (use http, https or file)")


def decode_and_prepare(data: bytes) -> tuple[Image.Image, tuple[int, int]]:
    """Returns (RGB image with longest side <= MAX_SIDE, original (width, height) after orientation fix).
    EXIF orientation is applied because the model was trained on upright photos and the returned boxes are
    relative to the upright photo."""
    try:
        img = Image.open(io.BytesIO(data))
        if img.size[0] * img.size[1] > MAX_PIXELS:
            raise FileUnreachable("image has too many pixels")
        img.load()
        img = ImageOps.exif_transpose(img).convert("RGB")
    except FileUnreachable:
        raise
    except Exception:  # noqa: BLE001 - any decoder failure means "not a usable image"
        raise FileUnreachable("not a readable image (use JPEG, PNG or WebP)") from None
    original = img.size
    if max(original) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    return img, original
