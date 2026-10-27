"""The trained YOLO11n damage detector, wrapped so the rest of the service never touches Ultralytics.

`ultralytics` is imported inside YoloDetector so that everything else (and the tests, which use a fake detector)
works without it.
"""
import os
import threading
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .classes import CLASS_NAMES

MODEL_VERSION = "damage-yolo11n-1.0.0"
DEFAULT_WEIGHTS = Path(__file__).resolve().parents[2] / "models" / "damage_best.pt"
IMGSZ = 640
FLOOR = 0.05  # candidates below this are discarded; same floor as the evaluation notebook
NMS_IOU = 0.7  # same as the evaluation


@dataclass(frozen=True)
class RawDetection:
    label: str
    score: float
    box: tuple[float, float, float, float]  # x1, y1, x2, y2, normalised 0-1, origin top-left


class YoloDetector:
    model_version = MODEL_VERSION

    def __init__(self, weights: Path, imgsz: int = IMGSZ):
        if not Path(weights).exists():
            raise FileNotFoundError(
                f"Damage weights not found at {weights}. Copy damage_best.pt there, or set DAMAGE_WEIGHTS.")
        from ultralytics import YOLO  # imported here on purpose (see module docstring)

        self._model = YOLO(str(weights))
        names = [self._model.names[i] for i in sorted(self._model.names)]
        if names != CLASS_NAMES:  # a mismatch would silently mislabel every detection
            raise RuntimeError(f"Model classes {names} do not match expected {CLASS_NAMES}")
        self._imgsz = imgsz
        self._lock = threading.Lock()  # one inference at a time; the model object is shared by all requests

    def detect(self, img: Image.Image) -> list[RawDetection]:
        with self._lock:
            result = self._model.predict(img, imgsz=self._imgsz, conf=FLOOR, iou=NMS_IOU, device="cpu", verbose=False)[0]
        boxes = result.boxes
        xyxyn = boxes.xyxyn.cpu().numpy()
        scores = boxes.conf.cpu().numpy()
        classes = boxes.cls.cpu().numpy().astype(int)
        return [RawDetection(CLASS_NAMES[c], float(s), tuple(float(v) for v in b)) for b, s, c in zip(xyxyn, scores, classes)]

    def warmup(self) -> None:
        """One dummy inference so the first real request is not slower than the rest."""
        self.detect(Image.new("RGB", (self._imgsz, self._imgsz), (127, 127, 127)))


def load_detector() -> YoloDetector:
    return YoloDetector(Path(os.getenv("DAMAGE_WEIGHTS", str(DEFAULT_WEIGHTS))))
