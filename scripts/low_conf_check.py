"""Diagnose what the damage detector sees in an uploaded photo, including detections the service drops.

Usage (repo root, backend running):
    .\\ml-services\\.venv\\Scripts\\python.exe scripts\\low_conf_check.py <applicationId>

For each car photo of the application it runs the REAL model (ml-services/models/damage_best.pt)
at confidence 0.05 and prints every detection, marking those the service keeps (score >= 0.35).
It runs at the trained size (640) and at 960, only to see whether resolution matters.
DIAGNOSIS ONLY: do not tune the threshold or anything else on a single photo.
"""
import io
import sys
from pathlib import Path

import requests
from PIL import Image
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "ml-services" / "models" / "damage_best.pt"
API = "http://localhost:4000"
KEPT_AT = 0.35  # the service's threshold (chosen on the validation split)

if len(sys.argv) < 2:
    sys.exit("usage: low_conf_check.py <applicationId>")
if not MODEL.exists():
    sys.exit(f"model not found: {MODEL}")

app = requests.get(f"{API}/api/applications/{sys.argv[1]}", timeout=30).json()
photos = [a for a in app.get("assets", []) if a["type"] == "CAR_IMAGE"]
if not photos:
    sys.exit("this application has no car photos")

model = YOLO(str(MODEL))
for a in photos:
    raw = requests.get(a["fileUrl"], timeout=30).content
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    orient = Image.open(io.BytesIO(raw)).getexif().get(274)
    print(f"\n=== {a['originalName']}  size {img.size[0]}x{img.size[1]}  EXIF orientation tag: {orient}")
    for imgsz in (640, 960):
        res = model.predict(img, imgsz=imgsz, conf=0.05, verbose=False)[0]
        rows = []
        for b in res.boxes:
            x1, y1, x2, y2 = b.xyxyn[0].tolist()
            rows.append((float(b.conf[0]), model.names[int(b.cls[0])], x1, y1, x2 - x1, y2 - y1))
        rows.sort(reverse=True)
        print(f"--- imgsz {imgsz}: {len(rows)} detection(s) at conf >= 0.05, "
              f"{sum(r[0] >= KEPT_AT for r in rows)} at >= {KEPT_AT} (what the service keeps)")
        for conf, name, x, y, w, h in rows:
            tag = "KEPT " if conf >= KEPT_AT else "below"
            print(f"    {tag}  {name:<14} score {conf:.3f}  box x={x:.2f} y={y:.2f} w={w:.2f} h={h:.2f}")
