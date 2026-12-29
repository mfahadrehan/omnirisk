"""The trained YOLO11s damage detector + YOLO11s-seg car-parts detector, wrapped so the rest of the service never touches Ultralytics."""
import os
import threading
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .classes import CLASS_NAMES

MODEL_VERSION = "damage-yolo11s-2.0.0"
DEFAULT_WEIGHTS = Path(__file__).resolve().parents[2] / "models" / "damage_best.pt"
DEFAULT_PARTS_WEIGHTS = Path(__file__).resolve().parents[2] / "models" / "parts_best.pt"
IMGSZ = 800
PARTS_IMGSZ = 640
FLOOR = 0.05  # candidates below this are discarded; same floor as the evaluation notebook
PARTS_CONF = 0.30
NMS_IOU = 0.7  # same as the evaluation


@dataclass(frozen=True)
class RawDetection:
    label: str
    score: float
    box: tuple[float, float, float, float]  # x1, y1, x2, y2, normalised 0-1, origin top-left


class YoloDetector:
    model_version = MODEL_VERSION

    def __init__(self, weights: Path, imgsz: int = IMGSZ, parts_weights: Path | None = DEFAULT_PARTS_WEIGHTS):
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

        self._parts_model = None
        if parts_weights and Path(parts_weights).exists():
            self._parts_model = YOLO(str(parts_weights))

    def detect(self, img: Image.Image) -> list[RawDetection]:
        with self._lock:
            result = self._model.predict(img, imgsz=self._imgsz, conf=FLOOR, iou=NMS_IOU, device="cpu", verbose=False)[0]
        boxes = result.boxes
        xyxyn = boxes.xyxyn.cpu().numpy()
        scores = boxes.conf.cpu().numpy()
        classes = boxes.cls.cpu().numpy().astype(int)
        return [RawDetection(CLASS_NAMES[c], float(s), tuple(float(v) for v in b)) for b, s, c in zip(xyxyn, scores, classes)]

    def detect_parts(self, img: Image.Image) -> list[RawDetection]:
        if self._parts_model is None:
            return []
        with self._lock:
            result = self._parts_model.predict(img, imgsz=PARTS_IMGSZ, conf=PARTS_CONF, iou=NMS_IOU, device="cpu", verbose=False)[0]
        boxes = result.boxes
        xyxyn = boxes.xyxyn.cpu().numpy()
        scores = boxes.conf.cpu().numpy()
        classes = boxes.cls.cpu().numpy().astype(int)
        names = self._parts_model.names
        return [RawDetection(names[c], float(s), tuple(float(v) for v in b)) for b, s, c in zip(xyxyn, scores, classes)]

    def warmup(self) -> None:
        """One dummy inference so the first real request is not slower than the rest."""
        self.detect(Image.new("RGB", (self._imgsz, self._imgsz), (127, 127, 127)))
        if self._parts_model is not None:
            self.detect_parts(Image.new("RGB", (PARTS_IMGSZ, PARTS_IMGSZ), (127, 127, 127)))


def load_detector() -> YoloDetector:
    dmg_w = Path(os.getenv("DAMAGE_WEIGHTS", str(DEFAULT_WEIGHTS)))
    parts_w = Path(os.getenv("PARTS_WEIGHTS", str(DEFAULT_PARTS_WEIGHTS)))
    return YoloDetector(dmg_w, imgsz=IMGSZ, parts_weights=parts_w)