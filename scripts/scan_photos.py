"""Scan CarDD test photos with the REAL damage service (port 8001) to choose demo photos.

Usage (repo root, venv active, damage service running):
    python scripts\\scan_photos.py 3      # first 3 photos only (smoke test)
    python scripts\\scan_photos.py        # all test photos

Writes docs/results/demo_photo_scan.csv (real service output). This only helps pick demo inputs;
the test split must not be used to tune anything.
"""
import csv
import sys
import time
from collections import Counter
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
IMG_DIR = ROOT / "ml-services" / "data" / "yolo" / "cardd_det" / "images" / "test"
OUT = ROOT / "docs" / "results" / "demo_photo_scan.csv"
URL = "http://127.0.0.1:8001/v1/damage/detect/upload"

limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
files = sorted(IMG_DIR.glob("*.jpg"))
if not files:
    sys.exit(f"No .jpg files in {IMG_DIR}")
if limit:
    files = files[:limit]

rows = []
for i, p in enumerate(files, 1):
    t0 = time.time()
    try:
        r = requests.post(URL, data=p.read_bytes(), headers={"Content-Type": "application/octet-stream"}, timeout=60)
        j = r.json()
    except Exception as e:  # keep scanning; report the failure
        rows.append({"file": p.name, "damageCount": "", "overallSeverity": "", "confidence": "", "warnings": f"request_failed:{e}", "seconds": ""})
        continue
    if r.status_code != 200:
        rows.append({"file": p.name, "damageCount": "", "overallSeverity": "", "confidence": "", "warnings": f"http_{r.status_code}:{j.get('error', {}).get('code')}", "seconds": ""})
        continue
    s = j.get("summary", {})
    rows.append({
        "file": p.name,
        "damageCount": s.get("damageCount"),
        "overallSeverity": s.get("overallSeverity"),
        "confidence": j.get("confidence"),
        "warnings": ";".join(j.get("warnings", [])),
        "seconds": round(time.time() - t0, 2),
    })
    if i % 50 == 0:
        print(f"  {i}/{len(files)} done", flush=True)

OUT.parent.mkdir(parents=True, exist_ok=True)
with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

ok = [r for r in rows if r["damageCount"] != ""]
print(f"\nscanned {len(rows)} photos, {len(ok)} answered, {len(rows) - len(ok)} failed")
print("overallSeverity counts:", dict(Counter(r["overallSeverity"] for r in ok)))


def show(title, items):
    print(f"\n{title}")
    for r in items[:6]:
        print(f"  {r['file']:<14} count={r['damageCount']} severity={r['overallSeverity']} conf={r['confidence']} warnings={r['warnings'] or '-'}")


none = [r for r in ok if r["damageCount"] == 0]
minor = sorted([r for r in ok if r["overallSeverity"] == "minor"], key=lambda r: -(r["confidence"] or 0))
severe = sorted([r for r in ok if r["overallSeverity"] == "severe"], key=lambda r: (-(r["damageCount"] or 0), -(r["confidence"] or 0)))
show("no damage found (weak evidence: detector recall is 0.61):", none)
show("minor only, highest confidence:", minor)
show("severe, most items first:", severe)
print(f"\nfull table: {OUT}")
