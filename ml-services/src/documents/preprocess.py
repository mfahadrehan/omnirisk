"""Basic image cleanup before OCR: grayscale, size normalisation, contrast stretch,
deskew, threshold. Uses OpenCV (already installed with ultralytics) and numpy.

Simplified on purpose: classical image processing with fixed parameters, no learned
model. The numbers below are design constants, not tuned on real scans.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

TARGET_LONG_SIDE = (1600, 3500)  # upscale below the first value, downscale above the second
SKEW_SEARCH_DEGREES = 10.0       # we search -10..+10 degrees
SKEW_MIN_APPLY = 0.3             # ignore smaller angles (noise)
MIN_CONTRAST_RANGE = 20          # below this the page is treated as blank


@dataclass
class Cleaned:
    image: Image.Image   # what Tesseract sees
    scale: float         # cleaned pixels per original pixel (to map boxes back)
    deskew_angle: float  # degrees applied (0.0 if none)
    sharpness: float     # variance of the Laplacian at a fixed size; low = blurry
    contrast: float      # p99 - p1 grey-level range of the original; low = washed out


def _resize(gray: np.ndarray) -> tuple[np.ndarray, float]:
    long_side = max(gray.shape)
    lo, hi = TARGET_LONG_SIDE
    if long_side < lo:
        scale = min(2.0, lo / long_side)
        return cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC), scale
    if long_side > hi:
        scale = hi / long_side
        return cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA), scale
    return gray, 1.0


def stretch_contrast(gray: np.ndarray) -> np.ndarray:
    lo, hi = np.percentile(gray, (0.5, 99.5))
    if hi - lo < MIN_CONTRAST_RANGE:
        return gray
    out = (gray.astype(np.float32) - lo) * (255.0 / (hi - lo))
    return np.clip(out, 0, 255).astype(np.uint8)


def estimate_skew(gray: np.ndarray) -> float:
    """Projection-profile method: the rotation that makes text rows sharpest wins."""
    h, w = gray.shape
    k = 900 / max(h, w)
    small = cv2.resize(gray, (max(1, int(w * k)), max(1, int(h * k))), interpolation=cv2.INTER_AREA)
    _, bw = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    centre = (bw.shape[1] / 2, bw.shape[0] / 2)

    def score(angle: float) -> float:
        m = cv2.getRotationMatrix2D(centre, angle, 1.0)
        rot = cv2.warpAffine(bw, m, (bw.shape[1], bw.shape[0]), flags=cv2.INTER_LINEAR)
        return float(np.var(rot.sum(axis=1, dtype=np.float64)))

    coarse = max(np.arange(-SKEW_SEARCH_DEGREES, SKEW_SEARCH_DEGREES + 0.01, 1.0), key=score)
    fine = max(np.arange(coarse - 1.0, coarse + 1.01, 0.2), key=score)
    return float(round(fine, 1))


def rotate(gray: np.ndarray, angle: float) -> np.ndarray:
    h, w = gray.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(gray, m, (w, h), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=255)


def clean_for_ocr(img: Image.Image, binarize: bool = True) -> Cleaned:
    gray = np.asarray(img.convert("L"))
    p1, p99 = np.percentile(gray, (1, 99))
    contrast = float(p99 - p1)

    gray, scale = _resize(gray)
    ref = cv2.resize(gray, (1600, int(1600 * gray.shape[0] / gray.shape[1])), interpolation=cv2.INTER_AREA)
    sharpness = float(cv2.Laplacian(ref, cv2.CV_64F).var())

    gray = stretch_contrast(gray)
    angle = estimate_skew(gray)
    if abs(angle) >= SKEW_MIN_APPLY:
        gray = rotate(gray, angle)
    else:
        angle = 0.0
    if binarize:
        _, gray = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return Cleaned(Image.fromarray(gray), scale, angle, sharpness, contrast)
