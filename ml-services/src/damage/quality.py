"""Photo-quality flags for the damage service: blurry, low_light, reflection, low_resolution.

*** HEURISTICS, NOT LEARNED MODELS, AND NOT SCORED. *** CarDD has no quality labels, so nothing here can be
evaluated against ground truth. The rules are simple image statistics:
  low_resolution : shortest side of the ORIGINAL photo < MIN_SIDE_PX (a fixed design constant, not measured)
  blurry         : sharpness (variance of a Laplacian filter) below a threshold
  low_light      : mean brightness below a threshold
  reflection     : fraction of near-white pixels (>= 250 of 255) above a threshold
The last three thresholds are calibrated on the CarDD TRAIN photos: blurry and low_light flag the lowest 2%,
reflection flags the highest 2%. So they say "unusual compared with the dataset", by construction ~2% of
dataset photos get each flag. Phone photos can differ from CarDD photos; treat the flags as hints.

Calibrate (from ml-services, venv active):
    python -m src.damage.quality
Writes src/damage/quality_thresholds.json. Without that file the service still runs, only checks low_resolution,
and adds the warning "quality_checks_not_calibrated" to every response (never silent).
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

DEFAULT_CONFIG = Path(__file__).with_name("quality_thresholds.json")
FLAGS = ("blurry", "low_light", "reflection", "low_resolution")
MIN_SIDE_PX = 320   # design constant (not measured)
ANALYSIS_SIDE = 640  # statistics are computed on a copy with the longest side at most this
PERCENTILE = 2.0


def image_metrics(img: Image.Image, original_size=None) -> dict:
    """Sharpness, brightness and saturated-pixel fraction. original_size = (width, height) of the photo before
    any downscaling (used for low_resolution)."""
    width, height = original_size or img.size
    gray = img.convert("L")
    scale = ANALYSIS_SIDE / max(gray.size)
    if scale < 1:
        gray = gray.resize((round(gray.size[0] * scale), round(gray.size[1] * scale)), Image.BILINEAR)
    a = np.asarray(gray, dtype=np.float32)
    if min(a.shape) >= 3:
        lap = 4 * a[1:-1, 1:-1] - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:]
        sharpness = float(lap.var())
    else:
        sharpness = 0.0
    return {"width": int(width), "height": int(height), "sharpness": sharpness,
            "brightness": float(a.mean()), "saturated_fraction": float((a >= 250).mean())}


def flags(metrics: dict, thresholds: dict | None) -> list[str]:
    found = []
    if thresholds:
        if metrics["sharpness"] < thresholds["blurry_below"]:
            found.append("blurry")
        if metrics["brightness"] < thresholds["low_light_below"]:
            found.append("low_light")
        if metrics["saturated_fraction"] > thresholds["reflection_above"]:
            found.append("reflection")
    if min(metrics["width"], metrics["height"]) < MIN_SIDE_PX:
        found.append("low_resolution")
    return found


def load_thresholds(path=DEFAULT_CONFIG) -> dict | None:
    """None when the file does not exist (the service then skips blur/light/reflection checks)."""
    path = Path(path)
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: float(data[k]) for k in ("blurry_below", "low_light_below", "reflection_above")}


def calibrate(folder, out_path=DEFAULT_CONFIG, percentile: float = PERCENTILE) -> dict:
    paths = sorted(p for p in Path(folder).glob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not paths:
        raise SystemExit(f"No images found in {folder}")
    rows = []
    for p in paths:
        with Image.open(p) as im:
            rows.append(image_metrics(im.convert("RGB")))
    sharp = np.array([r["sharpness"] for r in rows])
    bright = np.array([r["brightness"] for r in rows])
    sat = np.array([r["saturated_fraction"] for r in rows])
    config = {
        "NOTE": "HEURISTIC. Thresholds are percentiles of the CarDD train photos; no quality labels exist, so this cannot be scored.",
        "source": str(folder), "n_images": len(rows), "percentile": percentile,
        "blurry_below": round(float(np.percentile(sharp, percentile)), 4),
        "low_light_below": round(float(np.percentile(bright, percentile)), 4),
        "reflection_above": round(float(np.percentile(sat, 100 - percentile)), 4),
        "min_side_px_low_resolution": MIN_SIDE_PX,
        "summary": {name: {"min": round(float(v.min()), 4), "median": round(float(np.median(v)), 4), "max": round(float(v.max()), 4)}
                    for name, v in (("sharpness", sharp), ("brightness", bright), ("saturated_fraction", sat))},
    }
    Path(out_path).write_text(json.dumps(config, indent=2), encoding="utf-8")
    return config


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--images", default="data/yolo/cardd_det/images/train", help="folder of TRAIN photos")
    parser.add_argument("--out", default=str(DEFAULT_CONFIG))
    args = parser.parse_args()
    cfg = calibrate(args.images, args.out)
    print(f"Calibrated on {cfg['n_images']} photos. Thresholds (flag if ...):")
    print(f"  blurry     : sharpness  < {cfg['blurry_below']}")
    print(f"  low_light  : brightness < {cfg['low_light_below']}")
    print(f"  reflection : saturated  > {cfg['reflection_above']}")
    print(f"  low_resolution: shortest side < {MIN_SIDE_PX} px (fixed rule)")
    print("Distribution (min / median / max):")
    for name, s in cfg["summary"].items():
        print(f"  {name:19s} {s['min']} / {s['median']} / {s['max']}")
    print(f"Saved: {args.out}\nREMINDER: heuristics, cannot be scored.")


if __name__ == "__main__":
    main()
